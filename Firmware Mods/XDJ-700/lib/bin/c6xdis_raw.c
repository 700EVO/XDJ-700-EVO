/* c6xdis_raw: disassemble raw DSP memory images. usage: c6xdis_raw file@addr [file@addr ...] < addresses
   (or: c6xdis_raw ... -r lo:hi  to dump a range) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include "c66x_decode.h"
typedef struct { uint32_t addr; size_t size; uint8_t *data; } span;
static span spans[8]; static unsigned nspans;
static int reader(void *op, uint32_t a, uint8_t *w){
    for (unsigned i=0;i<nspans;i++) if (a>=spans[i].addr && a+32<=spans[i].addr+spans[i].size){ memcpy(w, spans[i].data+(a-spans[i].addr), 32); return 0; }
    return -1;
}
int main(int argc, char **argv){
    uint32_t rlo=0, rhi=0;
    for (int i=1;i<argc;i++){
        if (!strcmp(argv[i],"-r") && i+1<argc){ sscanf(argv[++i],"%x:%x",&rlo,&rhi); continue; }
        char *at=strchr(argv[i],'@'); if(!at) continue; *at=0;
        FILE *f=fopen(argv[i],"rb"); if(!f){perror(argv[i]);return 1;}
        fseek(f,0,SEEK_END); long n=ftell(f); fseek(f,0,SEEK_SET);
        span *s=&spans[nspans++]; s->addr=strtoul(at+1,NULL,0); s->size=n; s->data=malloc(n); fread(s->data,1,n,f); fclose(f);
    }
    char line[64], text[160];
    if (rhi){
        for (uint32_t a=rlo; a<rhi; a+=4){
            c66x_insn in; int n=c66x_decode(reader,NULL,a,&in,text,sizeof text);
            if (n<0){ printf("%08x\t<read error>\n",a); continue; }
            bool par = in.opc>=0 && c66x_prev_parallel(reader,NULL,a);
            printf("%08x\t%s%s\n",a,par?"|| ":"",text);
        }
        return 0;
    }
    while (fgets(line,sizeof line,stdin)){
        uint32_t a=strtoul(line,NULL,0); c66x_insn in; int n=c66x_decode(reader,NULL,a,&in,text,sizeof text);
        if (n<0){ printf("%08x\t<read error>\n",a); continue; }
        bool par = in.opc>=0 && c66x_prev_parallel(reader,NULL,a);
        printf("%08x\t%s%s\n",a,par?"|| ":"",text);
    }
    return 0;
}
