; ==============================================================================
; m342_multi_dpcm_init.asm - 引导与初始化 (放在 Superbank 0)
; ==============================================================================
    .base $E000

Reset:
    sei
    cld
    ldx #$FF
    txs
    lda #$40
    sta $4017
    ldx #0
    stx $2000
    stx $2001
    stx $4010

WaitVblank:
    bit $2002
    bpl WaitVblank

    ; ★ 为多曲目准备的全局变量安全清理
    lda #0
    sta $10     ; $10 = CURSOR_POS (起始默认为第 0 首)
    lda #2
    sta $11     ; $11 = PLAY_MODE (默认 2=顺序播放)

    ldx #0
CopyRam:
    lda SwitchCode, x
    sta $0300, x
    inx
    cpx #(SwitchCodeEnd - SwitchCode)
    bne CopyRam
    jmp $0300

SwitchCode:
    ; 第 1 次 512KB 超级大页弹射！指向 Superbank 1
    ; 物理偏移: 0020 (即 1 * $20)
    lda #$00
    sta $5000       
    lda #$20
    sta $5001       
    
    ; 经典 M342 寄存器写死配置不变
    lda #$E0
    sta $5002
    lda #$80
    sta $5003
    lda #$00
    sta $5004
    sta $5005
    lda #$14
    sta $5006
    lda #$0B
    sta $5007       
    jmp ($FFFC)     ; 飞往 main_bank.bin 所在的 Reset
SwitchCodeEnd:

NMI: rti
IRQ: rti

    .pad $FFFA, $FF
    .dw NMI, Reset, IRQ