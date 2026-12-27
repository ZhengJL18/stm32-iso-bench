/* Selftest on a debugger / emulator. No pin changes. No UART required.
 * The two-word mailbox is deliberately not mapped into the data/bss regions.
 */
#include <stdint.h>
#include <stddef.h>
_Static_assert(sizeof(void *)==4 && sizeof(uint32_t)==4 && sizeof(int)==4,"use an ARM32 target");
_Static_assert(__BYTE_ORDER__==__ORDER_LITTLE_ENDIAN__,"little endian required");
extern int rm_selftest(void);

void target_test(void){
    volatile uint32_t *const mailbox=(volatile uint32_t *)0x20000000UL;
    mailbox[0]=0xfeed0001UL;mailbox[1]=0xffffffffUL;
    const int code=rm_selftest();
    mailbox[1]=(uint32_t)code;
    mailbox[0]=code==0?0xc010600dUL:0xc010baadUL;
    for(;;)__asm__ volatile ("nop");
}
void *memset(void *dst,int v,size_t n){
    unsigned char *d=dst;
    while(n--!=0U)*d++=(unsigned char)v;
    return dst;
}
void *memcpy(void *dst,const void *src,size_t n){
    unsigned char *d=dst;
    const unsigned char *s=src;
    while(n--!=0U)*d++=*s++;
    return dst;
}
