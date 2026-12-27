/* Small helpers so Python need not know the C structure layouts. */
#include <stdlib.h>
#include <string.h>
#include <86box/vid_ibm_ia_host.h>
ia_host_t *t_new(int banks){ia_host_t*i=malloc(sizeof*i);if(!ia_host_init(i,banks))abort();return i;}
void t_free(ia_host_t*i){ia_host_close(i);free(i);}
uint8_t *t_code(ia_host_t*i){return i->code;} uint8_t *t_local(ia_host_t*i){return i->local;}
dcp_t *t_dcp(ia_host_t*i){return &i->dcp;} uint32_t t_pc(ia_host_t*i){return i->dcp.pc;} int t_stop(ia_host_t*i){return i->dcp.stop;}
uint32_t t_reg(ia_host_t*i,int n){return i->dcp.r[n];} int t_running(ia_host_t*i){return i->running;}
uint32_t t_io(ia_host_t*i,int n){return i->dcp_io[n];}
void t_mca(ia_host_t*i,uint8_t(*r)(void*,uint32_t),void(*w)(void*,uint32_t,uint8_t)){i->mca_read=r;i->mca_write=w;}
uint32_t t_flags(ia_host_t*i){return i->dcp.flags;}
void t_mon(ia_host_t*i,int m){i->monitor_id=m;}
static uint32_t lg[4096][2];static int ln;static void(*ow)(void*,uint8_t,uint32_t);
static void lw(void*p,uint8_t r,uint32_t v){if(ln<4096){lg[ln][0]=r;lg[ln++][1]=v;}ow(p,r,v);}
void t_log(ia_host_t*i,int on){if(!ow)ow=i->dcp.bus.io_write;i->dcp.bus.io_write=on?lw:ow;ln=0;}
int t_nlog(void){return ln;} uint32_t t_get(int k,int f){return lg[k][f];}
static uint32_t tr[200000];static int tn,ton;static uint16_t(*of)(void*,uint32_t);
static uint16_t fw(void*p,uint32_t a){ia_host_t*i=p;if(ton&&tn<200000&&(a==i->dcp.pc))tr[tn++]=a;return of(p,a);}
void t_trace(ia_host_t*i,int on){if(!of)of=i->dcp.bus.fetch;i->dcp.bus.fetch=fw;ton=on;tn=0;}
int t_ntr(void){return tn;} uint32_t t_tr(int k){return tr[k];}
static void vm(void*p,ia_vga_t*m){(void)p;m->width=738;m->lines=414;m->all_lines=449;}
static void vl(void*p,int l,uint8_t*x,int w){(void)p;for(int i=0;i<w;i++)x[i]=(l*3+i/9)&63;}
void t_vga(ia_host_t*i,int v){i->vga_mode=v?vm:0;i->vga_line=v?vl:0;}
uint32_t t_unk(ia_host_t*i){(void)i;return 0;}
void t_rom(ia_host_t*i,const uint8_t*d){memcpy(i->rom,d,16384);}
uint32_t t_cyc(ia_host_t*i){static uint64_t t;static uint32_t l;uint32_t c=i->dcp.clock;t+=(c>=l)?(c-l):c;l=c;return (uint32_t)t;}
