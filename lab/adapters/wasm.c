/* Test-only ABI adapter: use actual results and retained memory of the C kernel.
 * Type HJ_POINT is obtained from the generated public header, not a guessed ABI.
 */
#include "kernels.h"
static int32_t buffers[2][4097];
static hj_result result;
int32_t* buffer(int i) { return buffers[i]; }
int code(void) { return result.code; }
int32_t count(int n,int32_t limit) {
    result=hj_countShown((hj_vec){buffers[0],n},limit); return result.value;
}
int32_t units(int n,int m) {
    result=hj_sumUnits((hj_vec){buffers[0],n},(hj_vec){buffers[1],m}); return result.value;
}
int32_t projection(int32_t x,int32_t y,int32_t offset) {
    result=hj_projectX((HJ_POINT){.v_x=x,.v_y=y},offset); return result.value;
}
