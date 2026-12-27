cd /home/claude/ia/hw7; S=/home/claude/src/86Box
sed 's/timer_set_delay_u64(&dev->timer, \(.*\));/T_set(\1);/; s/!timer_is_enabled(&dev->timer)/(T_due() < 0)/; s/timer_disable(&dev->timer);//' $S/src/device/gpib_mca.c > /tmp/gpib_bench.c
sed 's|#include "../../src/86Box/src/device/gpib_mca.c"|#include <stdint.h>\nvoid T_set(uint64_t d); double T_due(void);\n#include "/tmp/gpib_bench.c"|; s|^static double due = -1;|static double due = -1; double T_due(void){return due;}|' ../hw6/play.c > /tmp/play.c
gcc -O1 -w -I$S/src/include -I$S/src/cpu -I/tmp/b/src/include -o /tmp/play /tmp/play.c || exit 1
mkdir -p bench; a=''; for i in 1 2 3; do a="$a out/PART$i.DAT bench/PART$i.OUT"; done; /tmp/play $a; python3 cmp7.py bench $1 1 2 3
