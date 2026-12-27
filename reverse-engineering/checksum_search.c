#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <wmmintrin.h>
#include <emmintrin.h>
#define D 24
static inline uint64_t cl(uint64_t a,uint64_t b){return _mm_cvtsi128_si64(_mm_clmulepi64_si128(_mm_cvtsi64_si128(a),_mm_cvtsi64_si128(b),0));}
static inline uint32_t red(uint64_t a,uint64_t p,uint64_t mu){uint64_t q=cl(a>>D,mu)>>D;return (a^cl(q,p))&0xffffff;}
static uint64_t barrett(uint64_t p){uint64_t r=1ull<<(2*D),q=0;for(int i=D;i>=0;i--)if(r>>(i+D)&1){q|=1ull<<i;r^=p<<i;}return q;}
static uint32_t rev(uint32_t v,int n){uint32_t r=0;for(int i=0;i<n;i++)r|=((v>>i)&1)<<(n-1-i);return r;}
static const int perm[6][3]={{0,1,2},{0,2,1},{1,0,2},{1,2,0},{2,0,1},{2,1,0}};
static uint32_t pack(const uint8_t*c,int pm,int br){uint32_t v=0;for(int i=0;i<3;i++){uint8_t b=c[perm[pm][i]];if(br)b=rev(b,8);v|=(uint32_t)b<<(8*i);}return v;}
int main(int c,char**v){
 uint32_t N=strtoul(v[1],0,0);int lo=atoi(v[2]),st=atoi(v[3]);
 /* inputs r,g,b -> outputs r,g,b; k = 0 or ff */
 uint8_t in[2][3][3],out[3][3]={{0x46,0x55,0x07},{0x2e,0x98,0x54},{0x88,0xff,0xe6}};
 for(int k=0;k<2;k++){uint8_t K=k?0xff:0;uint8_t t[3][3]={{K,K,K},{1,2,4},{K,K^0x55,(uint8_t)(255-K)}};for(int i=0;i<9;i++)((uint8_t*)in[k])[i]=((uint8_t*)t)[i];}
 for(uint32_t pp=lo*2+1;pp<1u<<24;pp+=2*st){
  uint64_t p=pp|1u<<24,mu=barrett(p);
  uint32_t x=2,s=1,a=1; /* s=sum_{i<n}x^i, a=x^n; start n=0 */
  s=0;a=1;
  for(int b=31-__builtin_clz(N);b>=0;b--){s=s^red(cl(s,a),p,mu);a=red(cl(a,a),p,mu);if(N>>b&1){s=red((uint64_t)s<<1,p,mu)^1;a=red((uint64_t)a<<1,p,mu);}}
  (void)x;
  for(int form=0;form<2;form++)for(int pm=0;pm<6;pm++)for(int br=0;br<2;br++){
   uint32_t o[3];for(int i=0;i<3;i++)o[i]=pack(out[i],pm,br);
   /* difference of two runs removes the start value */
   for(int k=0;k<2;k++){
    uint32_t dv=pack(in[k][0],pm,br)^pack(in[k][1],pm,br),dv2=pack(in[k][0],pm,br)^pack(in[k][2],pm,br);
    uint32_t w,w2;
    if(form==0){w=red(cl(s,dv),p,mu);if(w!=(o[0]^o[1]))continue;w2=red(cl(s,dv2),p,mu);}
    else{uint32_t t=dv,t2=dv2;w=w2=0;uint32_t taps=(uint32_t)(p&0xffffff);
     /* s'=(s<<1)|parity(s&T); characteristic polynomial taps reversed */
     uint32_t T=rev(taps,24);
     for(int i=0;i<24;i++){if(s>>i&1){w^=t;w2^=t2;}t=((t<<1)|__builtin_parity(t&T))&0xffffff;t2=((t2<<1)|__builtin_parity(t2&T))&0xffffff;}
     if(w!=(o[0]^o[1]))continue;}
    printf("N %u p %06x form %d perm %d br %d k %d second %s\n",N,pp,form,pm,br,k,w2==(o[0]^o[2])?"YES":"no");fflush(stdout);
   }}
 }}
