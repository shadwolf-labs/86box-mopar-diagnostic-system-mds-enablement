/* Plays PARTn.DAT of the GPIB test against gpib_mca.c and writes PARTn.OUT.
   usage: play PARTn.DAT PARTn.OUT */
#include "../../src/86Box/src/device/gpib_mca.c"
#include <stdio.h>
static double now; static gpib_mca_t *D;
uint64_t TIMER_USEC = 1000;
static double due = -1;
uint8_t mca_add(uint8_t (*r)(uint16_t,void*),void(*w)(uint16_t,uint8_t,void*),uint8_t(*f)(void*),void(*x)(void*),void*p){return 0;}
void mca_feedback_set(void){}
void io_sethandler(uint16_t b,uint16_t s,uint8_t(*a)(uint16_t,void*),uint16_t(*c)(uint16_t,void*),uint32_t(*d)(uint16_t,void*),void(*e)(uint16_t,uint8_t,void*),void(*f)(uint16_t,uint16_t,void*),void(*g)(uint16_t,uint32_t,void*),void*p){}
void io_removehandler(uint16_t b,uint16_t s,uint8_t(*a)(uint16_t,void*),uint16_t(*c)(uint16_t,void*),uint32_t(*d)(uint16_t,void*),void(*e)(uint16_t,uint8_t,void*),void(*f)(uint16_t,uint16_t,void*),void(*g)(uint16_t,uint32_t,void*),void*p){}
void picint_common(uint16_t n,int l,int s,uint8_t*i){}
int dma_channel_read(int c){return DMA_NODATA;} int dma_channel_write(int c,uint16_t v){return DMA_NODATA;}
void timer_add(pc_timer_t*t,void(*cb)(void*),void*p,int s){} 
#undef timer_set_delay_u64
void T_set(uint64_t d){ due = now + d/1000.0; }
static void adv(double us){ double e=now+us; while(due>=0 && due<=e){ now=due; due=-1; gpib_mca_poll(D);} now=e; }
static uint8_t rd(int r){ adv(0.7); uint8_t v=gpib_mca_read(D->io_base+r,D); adv(0.7); return v; }
static void wr(int r,uint8_t v){ adv(0.7); gpib_mca_write(D->io_base+r,v,D); adv(0.7); }
static uint8_t *S; static int P; static FILE *O;
static int b(void){return S[P++];} static int w(void){int x=b(); return x|b()<<8;}
static void o(int v){fputc(v,O);} static void ow(int v){o(v&255);o(v>>8);}
static int part(char*in,char*out);
int main(int c,char**v){ D=gpib_mca_init(NULL); gpib_mca_reset(D); gpib_mca_pos_write(0x103,0x1f,D); gpib_mca_pos_write(0x102,0x0f,D);
 for(int i=1;i+1<c;i+=2) if(part(v[i],v[i+1])) return 1; return 0; }
static int part(char*in,char*out){ FILE*f=fopen(in,"rb"); static uint8_t buf[200000]; fread(buf,1,sizeof buf,f); fclose(f); S=buf; P=0; O=fopen(out,"wb");
 static const uint8_t sig[17]={'G','P','I','B','T','S','T','1',3,0x33,0x53,0x0f,0x50,255,255,255,255}; fwrite(sig,1,17,O);
 for(;;){ int op=b(),r,n,x,i; 
  switch(op){ case 0: fclose(O); return 0;
  case 1: n=b(); P+=n; break;
  case 2: r=b(); x=b(); wr(r,x); adv(4); break;
  case 3: r=b(); o(rd(r)); adv(4); break;
  case 4: r=b(); x=w(); wr(r,x&255); wr(r+1,x>>8); adv(4); break;
  case 5: r=b(); x=rd(r); x|=rd(r+1)<<8; ow(x); adv(4); break;
  case 6: r=w(); n=w(); for(i=0;i<n;i++){o(rd(r+i));adv(3);} break;
  case 7: adv(b()*54925.0); break;
  case 8: adv(w()*15.09); break;
  case 9: case 10: { int fr=-1,fv=0; if(op==10){fr=b();fv=b();} r=b(); n=w(); int m=b(); double t0=now,nx=t0+15.09; int k=0,cur; if(fr>=0) wr(fr,fv); cur=rd(r); o(cur);
     while(n>0&&m>0){ x=rd(r); if(x!=cur){cur=x;ow(k);o(x);m--;} adv(1); if(now>=nx){nx+=15.09;k++;n--;} } ow(0xffff); o(cur); break; }
  case 18: o(3); for(i=0;i<8;i++) o(sig[9+i]); break;
  default: fprintf(stderr,"op %d\n",op); return 1; } } }
