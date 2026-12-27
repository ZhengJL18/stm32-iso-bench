/* STM32F103xC test image. No actuator pins configured. */
.syntax unified
.thumb
.cpu cortex-m3

.section .isr_vector, "a", %progbits
.align 9
.global start_vectors
start_vectors:
  .word _estack
  .word Reset_Handler
  .rept 94
  .word Default_Handler
  .endr

.section .text.Reset_Handler, "ax", %progbits
.thumb_func
.global Reset_Handler
.type Reset_Handler,%function
Reset_Handler:
  cpsid i
  ldr r0, =_estack
  mov sp, r0
  ldr r0, =0xe000ed08
  ldr r1, =start_vectors
  str r1, [r0]
  dsb
  isb
  ldr r0, =_data_load
  ldr r1, =_sdata
  ldr r2, =_edata
1:
  cmp r1,r2
  bhs 2f
  ldr r3,[r0],#4
  str r3,[r1],#4
  b 1b
2:
  ldr r1, =_sbss
  ldr r2, =_ebss
  movs r3,#0
3:
  cmp r1,r2
  bhs 4f
  str r3,[r1],#4
  b 3b
4:
  bl target_test
5:
  b 5b
.size Reset_Handler, .-Reset_Handler

.section .text.Default_Handler, "ax", %progbits
.thumb_func
.global Default_Handler
.type Default_Handler,%function
Default_Handler:
  ldr r0,=0x20000000
  ldr r1,=0xdead0001
  str r1,[r0]
  b .
.size Default_Handler, .-Default_Handler
.section .note.GNU-stack,"",%progbits
