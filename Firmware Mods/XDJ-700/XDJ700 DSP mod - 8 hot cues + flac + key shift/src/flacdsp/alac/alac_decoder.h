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
	File:		alac_decoder.h

	MODIFIED (XDJ-700 DSP mod, 2026-10-27): a C version of Apple's ALACDecoder.h (C++ class -> struct + functions)
	for a C-only DSP toolchain.  See alac_decoder.c for what changed.
*/

#ifndef ALAC_DECODER_H
#define ALAC_DECODER_H

#include <stdint.h>

struct BitBuffer;

typedef struct
{
	uint32_t	frameLength;
	uint8_t		compatibleVersion;
	uint8_t		bitDepth;
	uint8_t		pb;
	uint8_t		mb;
	uint8_t		kb;
	uint8_t		numChannels;
	uint16_t	maxRun;
	uint32_t	maxFrameBytes;
	uint32_t	avgBitRate;
	uint32_t	sampleRate;
} alac_config;

typedef struct
{
	alac_config	mConfig;
	uint16_t	mActiveElements;
	int32_t *	mMixBufferU;
	int32_t *	mMixBufferV;
	int32_t *	mPredictor;
	uint16_t *	mShiftBuffer;	/* points into mPredictor's memory */
	int		mSawEnd;	/* the last alac_decode() reached the packet's END element */
	uint32_t	mChannelsDecoded;	/* channels the last alac_decode() decoded from the packet */
} alac_decoder;

enum
{
	kALACDec_ParamError	= -50,
	kALACDec_MemFullError	= -108
};

/* frees the buffers of a previous init */
void	alac_decoder_free( alac_decoder * d );
/* cookie: the 'alac' atom (with or without its 12-byte atom header, optionally behind a 'frma' atom) */
int32_t	alac_decoder_init( alac_decoder * d, const uint8_t * cookie, uint32_t cookieSize );
/* decode one packet: interleaved samples into sampleBuffer in the stream's bit depth (16: int16, 20/24: 3 bytes
   little endian, 32: int32), *outNumSamples = samples per channel; bits stands after the packet when it returns 0 */
int32_t	alac_decode( alac_decoder * d, struct BitBuffer * bits, uint8_t * sampleBuffer, uint32_t numSamples,
			uint32_t numChannels, uint32_t * outNumSamples );

#endif
