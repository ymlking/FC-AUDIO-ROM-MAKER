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

    ; ★ 纯净起跑线：在内存初始化 16 位坐标轴
    lda #0
    sta $02         ; $02 记录当前是第几个音频 Superbank，用于变色
    lda #$20
    sta $04         ; $04 物理偏移的低 8 位 (指向 512KB)
    lda #$00
    sta $05         ; $05 物理偏移的高 8 位

    ldx #0
CopyRam:
    lda SwitchCode, x
    sta $0300, x
    inx
    cpx #(SwitchCodeEnd - SwitchCode)
    bne CopyRam
    jmp $0300

SwitchCode:
    ; 第一次弹射
    lda $05
    sta $5000       
    lda $04
    sta $5001       
    lda #$E0
    sta $5002
    lda #$80
    sta $5003
    lda #$00
    sta $5004
	lda #$00
    sta $5005
    lda #$14
    sta $5006
    lda #$0B
    sta $5007       
    jmp ($FFFC)     
SwitchCodeEnd:

NMI: rti
IRQ: rti
    .pad $FFFA, $FF
    .dw NMI, Reset, IRQ