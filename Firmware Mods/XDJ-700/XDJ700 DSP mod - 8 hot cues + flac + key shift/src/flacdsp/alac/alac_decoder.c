/*
 * Copyright (c) 2011 Apple Inc. All rights reserved.
 *
 * @APPLE_APACHE_LICENSE_HEADER_START@
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * @APPLE_APACHE_LICENSE_HEADER_END@
 */

/*
	File:		alac_decoder.c

	MODIFIED (XDJ-700 DSP mod, 2026-10-27): Apple's ALACDecoder.cpp (macosforge/alac, commit c38887c5) as C for a
	C-only DSP toolchain (ALACDecoder.cpp.orig next to this file is the original).  The decode logic is unchanged.
	Changes:
	  - the class became a struct (alac_decoder) and free functions; constructor / destructor -> alac_decoder_free();
	  - Init reads the ALACSpecificConfig fields byte by byte as big endian (the original swaps through
	    EndianPortable, which swaps on x86 only - wrong on the little-endian C674x and ARM - and reads the struct
	    through a cast);
	  - Decode reads on to the packet's END element after the channels (the original stops after the last channel
	    unless DEBUG): the caller gets the packet's length from the bit position, as the input is one continuous
	    stream of packets; mSawEnd tells whether END was reached, mChannelsDecoded how many channels the packet held
	    (a packet that ends before its channels - e.g. a stray END tag - is not a packet);
	  - Init frees buffers of an earlier Init (one decoder object is reused per stream);
	  - three bounds checks for a damaged or unexpected stream: a partial frame may not be longer than the frame
	    length (the buffers' size), a mono element beyond the channel count stops like a pair does, and Decode
	    refuses to run without buffers.
*/

#include <stdlib.h>
#include <string.h>

#include "alac_decoder.h"

#include "dplib.h"
#include "aglib.h"
#include "matrixlib.h"

#include "ALACBitUtilities.h"

/* (ALACAudioTypes.h's kALACVersion) */
#define kALACVersionDec		0

static void Zero16( int16_t * buffer, uint32_t numItems, uint32_t stride );
static void Zero24( uint8_t * buffer, uint32_t numItems, uint32_t stride );
static void Zero32( int32_t * buffer, uint32_t numItems, uint32_t stride );
static int32_t FillElement( struct BitBuffer * bits );
static int32_t DataStreamElement( struct BitBuffer * bits );

static uint32_t be32( const uint8_t * p ) { return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3]; }

void alac_decoder_free( alac_decoder * d )
{
	if ( d->mMixBufferU )
		free( d->mMixBufferU );
	if ( d->mMixBufferV )
		free( d->mMixBufferV );
	if ( d->mPredictor )
		free( d->mPredictor );
	d->mMixBufferU = NULL;
	d->mMixBufferV = NULL;
	d->mPredictor = NULL;
	d->mShiftBuffer = NULL;
}

/*
	Init()
	- initialize the decoder with the given configuration
*/
int32_t alac_decoder_init( alac_decoder * d, const uint8_t * inMagicCookie, uint32_t inMagicCookieSize )
{
	int32_t		status = ALAC_noErr;
	const uint8_t * theActualCookie = inMagicCookie;
	uint32_t theCookieBytesRemaining = inMagicCookieSize;
	alac_config	theConfig;

	alac_decoder_free( d );
	memset( &d->mConfig, 0, sizeof(d->mConfig) );

	// skip format ('frma') atom if present
	if (theCookieBytesRemaining >= 12 && theActualCookie[4] == 'f' && theActualCookie[5] == 'r' && theActualCookie[6] == 'm' && theActualCookie[7] == 'a')
	{
		theActualCookie += 12;
		theCookieBytesRemaining -= 12;
	}

	// skip 'alac' atom header if present
	if (theCookieBytesRemaining >= 12 && theActualCookie[4] == 'a' && theActualCookie[5] == 'l' && theActualCookie[6] == 'a' && theActualCookie[7] == 'c')
	{
		theActualCookie += 12;
		theCookieBytesRemaining -= 12;
	}

	// read the ALACSpecificConfig (24 bytes, big endian)
	if (theCookieBytesRemaining >= 24)
	{
		theConfig.frameLength = be32( theActualCookie + 0 );
		theConfig.compatibleVersion = theActualCookie[4];
		theConfig.bitDepth = theActualCookie[5];
		theConfig.pb = theActualCookie[6];
		theConfig.mb = theActualCookie[7];
		theConfig.kb = theActualCookie[8];
		theConfig.numChannels = theActualCookie[9];
		theConfig.maxRun = (uint16_t)(((uint32_t)theActualCookie[10] << 8) | theActualCookie[11]);
		theConfig.maxFrameBytes = be32( theActualCookie + 12 );
		theConfig.avgBitRate = be32( theActualCookie + 16 );
		theConfig.sampleRate = be32( theActualCookie + 20 );

		d->mConfig = theConfig;

		RequireAction( d->mConfig.compatibleVersion <= kALACVersionDec, return kALACDec_ParamError; );

		// allocate mix buffers
		d->mMixBufferU = (int32_t *) calloc( d->mConfig.frameLength * sizeof(int32_t), 1 );
		d->mMixBufferV = (int32_t *) calloc( d->mConfig.frameLength * sizeof(int32_t), 1 );

		// allocate dynamic predictor buffer
		d->mPredictor = (int32_t *) calloc( d->mConfig.frameLength * sizeof(int32_t), 1 );

		// "shift off" buffer shares memory with predictor buffer
		d->mShiftBuffer = (uint16_t *) d->mPredictor;

		RequireAction( (d->mMixBufferU != nil) && (d->mMixBufferV != nil) && (d->mPredictor != nil),
						status = kALACDec_MemFullError; goto Exit; );
	}
	else
	{
		status = kALACDec_ParamError;
	}

Exit:
	return status;
}

/*
	Decode()
	- the decoded samples are interleaved into the output buffer in the order they arrive in
	  the bitstream
*/
int32_t alac_decode( alac_decoder * d, struct BitBuffer * bits, uint8_t * sampleBuffer, uint32_t numSamples, uint32_t numChannels, uint32_t * outNumSamples )
{
	BitBuffer			shiftBits;
	uint32_t            bits1, bits2;
	uint8_t				tag;
	uint8_t				elementInstanceTag;
	AGParamRec			agParams;
	uint32_t				channelIndex;
	int16_t				coefsU[32];		// max possible size is 32 although NUMCOEPAIRS is the current limit
	int16_t				coefsV[32];
	uint8_t				numU, numV;
	uint8_t				mixBits;
	int8_t				mixRes;
	uint16_t			unusedHeader;
	uint8_t				escapeFlag;
	uint32_t			chanBits;
	uint8_t				bytesShifted;
	uint32_t			shift;
	uint8_t				modeU, modeV;
	uint32_t			denShiftU, denShiftV;
	uint16_t			pbFactorU, pbFactorV;
	uint16_t			pb;
	int16_t *			out16;
	uint8_t *			out20;
	uint8_t *			out24;
	int32_t *			out32;
	uint8_t				headerByte;
	uint8_t				partialFrame;
	uint32_t			extraBits;
	int32_t				val;
	uint32_t			i;
	int32_t             status;

	RequireAction( (bits != nil) && (sampleBuffer != nil) && (outNumSamples != nil), return kALACDec_ParamError; );
	RequireAction( numChannels > 0, return kALACDec_ParamError; );
	RequireAction( d->mPredictor != nil, return kALACDec_ParamError; );

	d->mActiveElements = 0;
	d->mSawEnd = 0;
	d->mChannelsDecoded = 0;
	channelIndex	= 0;

	status = ALAC_noErr;
	*outNumSamples = numSamples;

	while ( status == ALAC_noErr )
	{
		// bail if we ran off the end of the buffer
		RequireAction( bits->cur < bits->end, status = kALACDec_ParamError; goto Exit; );

		// copy global decode params for this element
		pb = d->mConfig.pb;

		// read element tag
		tag = BitBufferReadSmall( bits, 3 );
		switch ( tag )
		{
			case ID_SCE:
			case ID_LFE:
			{
				// (a channel more than the stream has: stop here, as the original does for a channel pair)
				if ( (channelIndex + 1) > numChannels )
					goto NoMoreChannels;

				// mono/LFE channel
				elementInstanceTag = BitBufferReadSmall( bits, 4 );
				d->mActiveElements |= (1u << elementInstanceTag);

				// read the 12 unused header bits
				unusedHeader = (uint16_t) BitBufferRead( bits, 12 );
				RequireAction( unusedHeader == 0, status = kALACDec_ParamError; goto Exit; );

				// read the 1-bit "partial frame" flag, 2-bit "shift-off" flag & 1-bit "escape" flag
				headerByte = (uint8_t) BitBufferRead( bits, 4 );

				partialFrame = headerByte >> 3;

				bytesShifted = (headerByte >> 1) & 0x3u;
				RequireAction( bytesShifted != 3, status = kALACDec_ParamError; goto Exit; );

				shift = bytesShifted * 8;

				escapeFlag = headerByte & 0x1;

				chanBits = d->mConfig.bitDepth - (bytesShifted * 8);

				// check for partial frame to override requested numSamples
				if ( partialFrame != 0 )
				{
					numSamples  = BitBufferRead( bits, 16 ) << 16;
					numSamples |= BitBufferRead( bits, 16 );
					RequireAction( numSamples <= d->mConfig.frameLength, status = kALACDec_ParamError; goto Exit; );
				}

				if ( escapeFlag == 0 )
				{
					// compressed frame, read rest of parameters
					mixBits	= (uint8_t) BitBufferRead( bits, 8 );
					mixRes	= (int8_t) BitBufferRead( bits, 8 );
					//Assert( (mixBits == 0) && (mixRes == 0) );		// no mixing for mono

					headerByte	= (uint8_t) BitBufferRead( bits, 8 );
					modeU		= headerByte >> 4;
					denShiftU	= headerByte & 0xfu;

					headerByte	= (uint8_t) BitBufferRead( bits, 8 );
					pbFactorU	= headerByte >> 5;
					numU		= headerByte & 0x1fu;

					for ( i = 0; i < numU; i++ )
						coefsU[i] = (int16_t) BitBufferRead( bits, 16 );

					// if shift active, skip the the shift buffer but remember where it starts
					if ( bytesShifted != 0 )
					{
						shiftBits = *bits;
						BitBufferAdvance( bits, (bytesShifted * 8) * numSamples );
					}

					// decompress
					set_ag_params( &agParams, d->mConfig.mb, (pb * pbFactorU) / 4, d->mConfig.kb, numSamples, numSamples, d->mConfig.maxRun );
					status = dyn_decomp( &agParams, bits, d->mPredictor, numSamples, chanBits, &bits1 );
					RequireNoErr( status, goto Exit; );

					if ( modeU == 0 )
					{
						unpc_block( d->mPredictor, d->mMixBufferU, numSamples, &coefsU[0], numU, chanBits, denShiftU );
					}
					else
					{
						// the special "numActive == 31" mode can be done in-place
						unpc_block( d->mPredictor, d->mPredictor, numSamples, nil, 31, chanBits, 0 );
						unpc_block( d->mPredictor, d->mMixBufferU, numSamples, &coefsU[0], numU, chanBits, denShiftU );
					}
				}
				else
				{
					//Assert( bytesShifted == 0 );

					// uncompressed frame, copy data into the mix buffer to use common output code
					shift = 32 - chanBits;
					if ( chanBits <= 16 )
					{
						for ( i = 0; i < numSamples; i++ )
						{
							val = (int32_t) BitBufferRead( bits, (uint8_t) chanBits );
							val = (val << shift) >> shift;
							d->mMixBufferU[i] = val;
						}
					}
					else
					{
						// BitBufferRead() can't read more than 16 bits at a time so break up the reads
						extraBits = chanBits - 16;
						for ( i = 0; i < numSamples; i++ )
						{
							val = (int32_t) BitBufferRead( bits, 16 );
							val = (val << 16) >> shift;
							d->mMixBufferU[i] = val | BitBufferRead( bits, (uint8_t) extraBits );
						}
					}

					mixBits = mixRes = 0;
					bits1 = chanBits * numSamples;
					bytesShifted = 0;
				}

				// now read the shifted values into the shift buffer
				if ( bytesShifted != 0 )
				{
					shift = bytesShifted * 8;
					//Assert( shift <= 16 );

					for ( i = 0; i < numSamples; i++ )
						d->mShiftBuffer[i] = (uint16_t) BitBufferRead( &shiftBits, (uint8_t) shift );
				}

				// convert 32-bit integers into output buffer
				switch ( d->mConfig.bitDepth )
				{
					case 16:
						out16 = &((int16_t *)sampleBuffer)[channelIndex];
						{
							uint32_t j;
							for ( i = 0, j = 0; i < numSamples; i++, j += numChannels )
								out16[j] = (int16_t) d->mMixBufferU[i];
						}
						break;
					case 20:
						out20 = (uint8_t *)sampleBuffer + (channelIndex * 3);
						copyPredictorTo20( d->mMixBufferU, out20, numChannels, numSamples );
						break;
					case 24:
						out24 = (uint8_t *)sampleBuffer + (channelIndex * 3);
						if ( bytesShifted != 0 )
							copyPredictorTo24Shift( d->mMixBufferU, d->mShiftBuffer, out24, numChannels, numSamples, bytesShifted );
						else
							copyPredictorTo24( d->mMixBufferU, out24, numChannels, numSamples );
						break;
					case 32:
						out32 = &((int32_t *)sampleBuffer)[channelIndex];
						if ( bytesShifted != 0 )
							copyPredictorTo32Shift( d->mMixBufferU, d->mShiftBuffer, out32, numChannels, numSamples, bytesShifted );
						else
							copyPredictorTo32( d->mMixBufferU, out32, numChannels, numSamples);
						break;
				}

				channelIndex += 1;
				*outNumSamples = numSamples;
				break;
			}

			case ID_CPE:
			{
				// if decoding this pair would take us over the max channels limit, bail
				if ( (channelIndex + 2) > numChannels )
					goto NoMoreChannels;

				// stereo channel pair
				elementInstanceTag = BitBufferReadSmall( bits, 4 );
				d->mActiveElements |= (1u << elementInstanceTag);

				// read the 12 unused header bits
				unusedHeader = (uint16_t) BitBufferRead( bits, 12 );
				RequireAction( unusedHeader == 0, status = kALACDec_ParamError; goto Exit; );

				// read the 1-bit "partial frame" flag, 2-bit "shift-off" flag & 1-bit "escape" flag
				headerByte = (uint8_t) BitBufferRead( bits, 4 );

				partialFrame = headerByte >> 3;

				bytesShifted = (headerByte >> 1) & 0x3u;
				RequireAction( bytesShifted != 3, status = kALACDec_ParamError; goto Exit; );

				shift = bytesShifted * 8;

				escapeFlag = headerByte & 0x1;

				chanBits = d->mConfig.bitDepth - (bytesShifted * 8) + 1;

				// check for partial frame length to override requested numSamples
				if ( partialFrame != 0 )
				{
					numSamples  = BitBufferRead( bits, 16 ) << 16;
					numSamples |= BitBufferRead( bits, 16 );
					RequireAction( numSamples <= d->mConfig.frameLength, status = kALACDec_ParamError; goto Exit; );
				}

				if ( escapeFlag == 0 )
				{
					// compressed frame, read rest of parameters
					mixBits		= (uint8_t) BitBufferRead( bits, 8 );
					mixRes		= (int8_t) BitBufferRead( bits, 8 );

					headerByte	= (uint8_t) BitBufferRead( bits, 8 );
					modeU		= headerByte >> 4;
					denShiftU	= headerByte & 0xfu;

					headerByte	= (uint8_t) BitBufferRead( bits, 8 );
					pbFactorU	= headerByte >> 5;
					numU		= headerByte & 0x1fu;
					for ( i = 0; i < numU; i++ )
						coefsU[i] = (int16_t) BitBufferRead( bits, 16 );

					headerByte	= (uint8_t) BitBufferRead( bits, 8 );
					modeV		= headerByte >> 4;
					denShiftV	= headerByte & 0xfu;

					headerByte	= (uint8_t) BitBufferRead( bits, 8 );
					pbFactorV	= headerByte >> 5;
					numV		= headerByte & 0x1fu;
					for ( i = 0; i < numV; i++ )
						coefsV[i] = (int16_t) BitBufferRead( bits, 16 );

					// if shift active, skip the interleaved shifted values but remember where they start
					if ( bytesShifted != 0 )
					{
						shiftBits = *bits;
						BitBufferAdvance( bits, (bytesShifted * 8) * 2 * numSamples );
					}

					// decompress and run predictor for "left" channel
					set_ag_params( &agParams, d->mConfig.mb, (pb * pbFactorU) / 4, d->mConfig.kb, numSamples, numSamples, d->mConfig.maxRun );
					status = dyn_decomp( &agParams, bits, d->mPredictor, numSamples, chanBits, &bits1 );
					RequireNoErr( status, goto Exit; );

					if ( modeU == 0 )
					{
						unpc_block( d->mPredictor, d->mMixBufferU, numSamples, &coefsU[0], numU, chanBits, denShiftU );
					}
					else
					{
						// the special "numActive == 31" mode can be done in-place
						unpc_block( d->mPredictor, d->mPredictor, numSamples, nil, 31, chanBits, 0 );
						unpc_block( d->mPredictor, d->mMixBufferU, numSamples, &coefsU[0], numU, chanBits, denShiftU );
					}

					// decompress and run predictor for "right" channel
					set_ag_params( &agParams, d->mConfig.mb, (pb * pbFactorV) / 4, d->mConfig.kb, numSamples, numSamples, d->mConfig.maxRun );
					status = dyn_decomp( &agParams, bits, d->mPredictor, numSamples, chanBits, &bits2 );
					RequireNoErr( status, goto Exit; );

					if ( modeV == 0 )
					{
						unpc_block( d->mPredictor, d->mMixBufferV, numSamples, &coefsV[0], numV, chanBits, denShiftV );
					}
					else
					{
						// the special "numActive == 31" mode can be done in-place
						unpc_block( d->mPredictor, d->mPredictor, numSamples, nil, 31, chanBits, 0 );
						unpc_block( d->mPredictor, d->mMixBufferV, numSamples, &coefsV[0], numV, chanBits, denShiftV );
					}
				}
				else
				{
					//Assert( bytesShifted == 0 );

					// uncompressed frame, copy data into the mix buffers to use common output code
					chanBits = d->mConfig.bitDepth;
					shift = 32 - chanBits;
					if ( chanBits <= 16 )
					{
						for ( i = 0; i < numSamples; i++ )
						{
							val = (int32_t) BitBufferRead( bits, (uint8_t) chanBits );
							val = (val << shift) >> shift;
							d->mMixBufferU[i] = val;

							val = (int32_t) BitBufferRead( bits, (uint8_t) chanBits );
							val = (val << shift) >> shift;
							d->mMixBufferV[i] = val;
						}
					}
					else
					{
						// BitBufferRead() can't read more than 16 bits at a time so break up the reads
						extraBits = chanBits - 16;
						for ( i = 0; i < numSamples; i++ )
						{
							val = (int32_t) BitBufferRead( bits, 16 );
							val = (val << 16) >> shift;
							d->mMixBufferU[i] = val | BitBufferRead( bits, (uint8_t)extraBits );

							val = (int32_t) BitBufferRead( bits, 16 );
							val = (val << 16) >> shift;
							d->mMixBufferV[i] = val | BitBufferRead( bits, (uint8_t)extraBits );
						}
					}

					bits1 = chanBits * numSamples;
					bits2 = chanBits * numSamples;
					mixBits = mixRes = 0;
					bytesShifted = 0;
				}

				// now read the shifted values into the shift buffer
				if ( bytesShifted != 0 )
				{
					shift = bytesShifted * 8;
					//Assert( shift <= 16 );

					for ( i = 0; i < (numSamples * 2); i += 2 )
					{
						d->mShiftBuffer[i + 0] = (uint16_t) BitBufferRead( &shiftBits, (uint8_t) shift );
						d->mShiftBuffer[i + 1] = (uint16_t) BitBufferRead( &shiftBits, (uint8_t) shift );
					}
				}

				// un-mix the data and convert to output format
				// - note that mixRes = 0 means just interleave so we use that path for uncompressed frames
				switch ( d->mConfig.bitDepth )
				{
					case 16:
						out16 = &((int16_t *)sampleBuffer)[channelIndex];
						unmix16( d->mMixBufferU, d->mMixBufferV, out16, numChannels, numSamples, mixBits, mixRes );
						break;
					case 20:
						out20 = (uint8_t *)sampleBuffer + (channelIndex * 3);
						unmix20( d->mMixBufferU, d->mMixBufferV, out20, numChannels, numSamples, mixBits, mixRes );
						break;
					case 24:
						out24 = (uint8_t *)sampleBuffer + (channelIndex * 3);
						unmix24( d->mMixBufferU, d->mMixBufferV, out24, numChannels, numSamples,
									mixBits, mixRes, d->mShiftBuffer, bytesShifted );
						break;
					case 32:
						out32 = &((int32_t *)sampleBuffer)[channelIndex];
						unmix32( d->mMixBufferU, d->mMixBufferV, out32, numChannels, numSamples,
									mixBits, mixRes, d->mShiftBuffer, bytesShifted );
						break;
				}

				channelIndex += 2;
				*outNumSamples = numSamples;
				break;
			}

			case ID_CCE:
			case ID_PCE:
			{
				// unsupported element, bail
				//AssertNoErr( tag );
				status = kALACDec_ParamError;
				break;
			}

			case ID_DSE:
			{
				// data stream element -- parse but ignore
				status = DataStreamElement( bits );
				break;
			}

			case ID_FIL:
			{
				// fill element -- parse but ignore
				status = FillElement( bits );
				break;
			}

			case ID_END:
			{
				// frame end, all done so byte align the frame and check for overruns
				BitBufferByteAlign( bits, 0 );
				//Assert( bits->cur == bits->end );
				d->mSawEnd = 1;
				d->mChannelsDecoded = channelIndex;
				goto Exit;
			}
		}

		// (the original stops here once every channel is decoded unless DEBUG; this version reads on to END, which
		//  ends the packet in a continuous stream of packets)
	}

NoMoreChannels:

	d->mChannelsDecoded = channelIndex;

	// if we get here and haven't decoded all of the requested channels, fill the remaining channels with zeros
	for ( ; channelIndex < numChannels; channelIndex++ )
	{
		switch ( d->mConfig.bitDepth )
		{
			case 16:
			{
				int16_t *	fill16 = &((int16_t *)sampleBuffer)[channelIndex];
				Zero16( fill16, numSamples, numChannels );
				break;
			}
			case 24:
			{
				uint8_t *	fill24 = (uint8_t *)sampleBuffer + (channelIndex * 3);
				Zero24( fill24, numSamples, numChannels );
				break;
			}
			case 32:
			{
				int32_t *	fill32 = &((int32_t *)sampleBuffer)[channelIndex];
				Zero32( fill32, numSamples, numChannels );
				break;
			}
		}
	}

Exit:
	return status;
}

/*
	FillElement()
	- they're just filler so we don't need 'em
*/
static int32_t FillElement( BitBuffer * bits )
{
	int16_t		count;

	// 4-bit count or (4-bit + 8-bit count) if 4-bit count == 15
	// - plus this weird -1 thing I still don't fully understand
	count = BitBufferReadSmall( bits, 4 );
	if ( count == 15 )
		count += (int16_t) BitBufferReadSmall( bits, 8 ) - 1;

	BitBufferAdvance( bits, count * 8 );

	RequireAction( bits->cur <= bits->end, return kALACDec_ParamError; );

	return ALAC_noErr;
}

/*
	DataStreamElement()
	- we don't care about data stream elements so just skip them
*/
static int32_t DataStreamElement( BitBuffer * bits )
{
	int32_t		data_byte_align_flag;
	uint16_t		count;

	// the tag associates this data stream element with a given audio element
	(void) BitBufferReadSmall( bits, 4 );

	data_byte_align_flag = BitBufferReadOne( bits );

	// 8-bit count or (8-bit + 8-bit count) if 8-bit count == 255
	count = BitBufferReadSmall( bits, 8 );
	if ( count == 255 )
		count += BitBufferReadSmall( bits, 8 );

	// the align flag means the bitstream should be byte-aligned before reading the following data bytes
	if ( data_byte_align_flag )
		BitBufferByteAlign( bits, 0 );

	// skip the data bytes
	BitBufferAdvance( bits, count * 8 );

	RequireAction( bits->cur <= bits->end, return kALACDec_ParamError; );

	return ALAC_noErr;
}

/*
	ZeroN()
	- helper routines to clear out output channel buffers when decoding fewer channels than requested
*/
static void Zero16( int16_t * buffer, uint32_t numItems, uint32_t stride )
{
	if ( stride == 1 )
	{
		memset( buffer, 0, numItems * sizeof(int16_t) );
	}
	else
	{
		uint32_t index;
		for ( index = 0; index < (numItems * stride); index += stride )
			buffer[index] = 0;
	}
}

static void Zero24( uint8_t * buffer, uint32_t numItems, uint32_t stride )
{
	if ( stride == 1 )
	{
		memset( buffer, 0, numItems * 3 );
	}
	else
	{
		uint32_t index;
		for ( index = 0; index < (numItems * stride * 3); index += (stride * 3) )
		{
			buffer[index + 0] = 0;
			buffer[index + 1] = 0;
			buffer[index + 2] = 0;
		}
	}
}

static void Zero32( int32_t * buffer, uint32_t numItems, uint32_t stride )
{
	if ( stride == 1 )
	{
		memset( buffer, 0, numItems * sizeof(int32_t) );
	}
	else
	{
		uint32_t index;
		for ( index = 0; index < (numItems * stride); index += stride )
			buffer[index] = 0;
	}
}
