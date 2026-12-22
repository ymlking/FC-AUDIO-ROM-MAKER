; ==============================================================================
; m342_multi_dpcm_main.asm - 纯血多曲目 DPCM 引擎 (真机防抽底毯·完美排版版)
; ==============================================================================
DPCM_RATE = {DPCM_RATE}

    .base $8000

; ===================================================
; ★ CHUNK 62 ($8000 - $9FFF) : 静态资源区 (8KB)
; ===================================================
main_font_data:
    .incbin "main_font.chr"

palette_data:
    .byte $11,$30,$30,$30, $11,$2A,$2A,$2A, $11,$28,$28,$28, $11,$30,$30,$30
    .byte $11,$30,$30,$30, $11,$2A,$2A,$2A, $11,$28,$28,$28, $11,$30,$30,$30

mode_tile_data:
    ; 0: 顺序播放
    .byte $82,$83, $86,$87, $66,$67, $6A,$6B
    .byte $84,$85, $88,$89, $68,$69, $6C,$6D 
    ; 1: 循环播放
    .byte $8A,$8B, $8E,$8F, $66,$67, $6A,$6B
    .byte $8C,$8D, $90,$91, $68,$69, $6C,$6D 
    ; 2: 单曲播放
    .byte $7E,$7F, $4E,$4F, $66,$67, $6A,$6B
    .byte $80,$81, $50,$51, $68,$69, $6C,$6D 
    ; 3: 单曲循环
    .byte $7E,$7F, $4E,$4F, $8A,$8B, $8E,$8F
    .byte $80,$81, $50,$51, $8C,$8D, $90,$91 
    ; 4: 随机播放
    .byte $A6,$A7, $72,$73, $66,$67, $6A,$6B
    .byte $A8,$A9, $74,$75, $68,$69, $6C,$6D

stat_tile_data:
    ; 0: 待机
    .byte $6E,$6F, $72,$73, $00,$00, $00,$00
    .byte $70,$71, $74,$75, $00,$00, $00,$00
    ; 1: 播放
    .byte $66,$67, $6A,$6B, $00,$00, $00,$00
    .byte $68,$69, $6C,$6D, $00,$00, $00,$00
    ; 2: 暂停 
    .byte $AA,$AB, $76,$77, $00,$00, $00,$00
    .byte $AC,$AD, $78,$79, $00,$00, $00,$00
    ; 3: 停止 (已弃用，统一映射为待机，保留字模以备后用)
    .byte $76,$77, $7A,$7B, $00,$00, $00,$00
    .byte $78,$79, $7C,$7D, $00,$00, $00,$00

digit_tiles:
    .byte $02, $04, $06, $08, $0A, $0C, $0E, $10, $12, $14

; ================== 绝对精准 32字节/行 像素级排版 ==================
main_nametable_data:
    .dsb 96, $00 
    
    ; Row 3: M342 DPCM 音频播放器 (居中)
    .byte $00,$00,$00,$00,$00,$00,  $2E,$08,$0A,$06, $00,  $38,$30,$32,$2E,  $00,  $92,$93, $96,$97, $66,$67, $6A,$6B, $9A,$9B,  $00,$00,$00,$00,$00,$00
    ; Row 4
    .byte $00,$00,$00,$00,$00,$00,  $2F,$09,$0B,$07, $00,  $39,$31,$33,$2F,  $00,  $94,$95, $98,$99, $68,$69, $6C,$6D, $9C,$9D,  $00,$00,$00,$00,$00,$00
    
    ; Row 5: 横线
    .byte $00, $37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37, $00
    
    ; Row 6 
    .dsb 32, $00
    
    ; Row 7: 歌手: 
    .byte $00,$00,$00, $3A,$3B, $3E,$3F, $16, $00,  $AE,$AF,$B0,$B1,$B2,$B3,$B4,$B5,$B6,$B7,$B8,$B9,$BA,$BB,$BC,$BD,$BE,$BF,$C0,$C1,  $00,$00,$00
    ; Row 8
    .byte $00,$00,$00, $3C,$3D, $40,$41, $17, $00,  $C2,$C3,$C4,$C5,$C6,$C7,$C8,$C9,$CA,$CB,$CC,$CD,$CE,$CF,$D0,$D1,$D2,$D3,$D4,$D5,  $00,$00,$00

    ; Row 9: 歌名:
    .byte $00,$00,$00, $3A,$3B, $42,$43, $16, $00,  $D6,$D7,$D8,$D9,$DA,$DB,$DC,$DD,$DE,$DF,$E0,$E1,$E2,$E3,$E4,$E5,$E6,$E7,$E8,$E9,  $00,$00,$00
    ; Row 10
    .byte $00,$00,$00, $3C,$3D, $44,$45, $17, $00,  $EA,$EB,$EC,$ED,$EE,$EF,$F0,$F1,$F2,$F3,$F4,$F5,$F6,$F7,$F8,$F9,$FA,$FB,$FC,$FD,  $00,$00,$00
    
    ; Row 11: 时间:
    .byte $00,$00,$00, $46,$47, $4A,$4B, $16, $00,  $02,$02,$16,$02,$02, $00, $18, $00, $02,$02,$16,$02,$02,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    ; Row 12
    .byte $00,$00,$00, $48,$49, $4C,$4D, $17, $00,  $03,$03,$17,$03,$03, $00, $19, $00, $03,$03,$17,$03,$03,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    
    ; Row 13: 曲目:
    .byte $00,$00,$00, $4E,$4F, $52,$53, $16, $00,  $02,$04, $00, $18, $00, $02,$04,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    ; Row 14
    .byte $00,$00,$00, $50,$51, $54,$55, $17, $00,  $03,$05, $00, $19, $00, $03,$05,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    
    ; Row 15: 状态:
    .byte $00,$00,$00, $56,$57, $5A,$5B, $16, $00,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    ; Row 16
    .byte $00,$00,$00, $58,$59, $5C,$5D, $17, $00,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    
    ; Row 17: 模式:
    .byte $00,$00,$00, $5E,$5F, $62,$63, $16, $00,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    ; Row 18
    .byte $00,$00,$00, $60,$61, $64,$65, $17, $00,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    
    ; Row 19 - 22
    .dsb 128, $00
    
    ; Row 23: [A]播放/暂停   [B]停止
    .byte $00,$00,$00,$00,$00,  $1A,$26,$1E, $66,$67, $6A,$6B, $18, $AA,$AB, $76,$77,  $00,$00,$00,  $1A,$28,$1E, $76,$77, $7A,$7B,  $00,$00,$00,$00,$00
    ; Row 24
    .byte $00,$00,$00,$00,$00,  $1B,$27,$1F, $68,$69, $6C,$6D, $19, $AC,$AD, $78,$79,  $00,$00,$00,  $1B,$29,$1F, $78,$79, $7C,$7D,  $00,$00,$00,$00,$00
    
    ; Row 25: [+]切歌   [SELECT]播放模式 
    .byte $00,$00,$00,  $1A,$1C,$1E, $A2,$A3, $3A,$3B,  $00,$00,$00,  $1A,$20,$22,$24,$22,$32,$2A,$1E, $66,$67, $6A,$6B, $5E,$5F, $62,$63,  $00,$00,$00
    ; Row 26
    .byte $00,$00,$00,  $1B,$1D,$1F, $A4,$A5, $3C,$3D,  $00,$00,$00,  $1B,$21,$23,$25,$23,$33,$2B,$1F, $68,$69, $6C,$6D, $60,$61, $64,$65,  $00,$00,$00
    
    ; Row 27 - 29 
    .dsb 96, $00

    .pad $A000, $FF

; ===================================================
; ★ CHUNK 61 ($A000 - $BFFF) : 曲目文本与指针区 (8KB)
; ===================================================
toc_start_sbk: .byte {TOC_START_SBK}
toc_start_sub: .byte {TOC_START_SUB}
toc_end_sbk:   .byte {TOC_END_SBK}
toc_end_sub:   .byte {TOC_END_SUB}

{TRACK_TOTAL_M}
{TRACK_TOTAL_S}

    .pad $C000, $FF

; ===================================================
; ★ AUDIO WINDOW ($C000 - $DFFF) : 动态映射区
; ===================================================
    .pad $E000, $FF

; ===================================================
; ★ CHUNK 63 ($E000 - $FFFF) : 核心代码逻辑区 (8KB)
; ===================================================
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

    txa
clear_ram:
    sta $0000, x
    sta $0100, x
    sta $0400, x
    sta $0500, x
    sta $0600, x
    sta $0700, x
    lda #$FF
    sta $0200, x
    lda #$00
    inx
    bne clear_ram

    ; ===== 随机种子与洗牌指针初始化 =====
    lda #$A5
    sta $14     ; $14 = RANDOM_SEED (初始种)
    lda #0
    sta $15     ; $15 = SHUFFLE_INDEX (洗牌指针)
    ; ====================================

    lda #0
    sta $11     ; PLAY_MODE 默认 0 = 顺序播放
    sta $10     ; CURSOR_POS 默认第 0 首
    sta $1F     ; BUFFER_STATE = 0

    lda #$40
    sta $4011

    ldx #0
CopyTramp:
    lda TrampData, x
    sta $0300, x
    inx
    cpx #(TrampEnd - TrampData)
    bne CopyTramp

    ldx #0
CopySafeSwitch:
    lda SafeSwitchData, x
    sta $0380, x
    inx
    cpx #(SafeSwitchEnd - SafeSwitchData)
    bne CopySafeSwitch

WaitV1:
    bit $2002
    bpl WaitV1
WaitV2:
    bit $2002
    bpl WaitV2

    lda #$80
    sta $A001
    
    lda #$40
    sta $8000
    lda #$00
    sta $8001
    lda #$41
    sta $8000
    lda #$02
    sta $8001
    lda #$42
    sta $8000
    lda #$04
    sta $8001
    lda #$43
    sta $8000
    lda #$05
    sta $8001
    lda #$44
    sta $8000
    lda #$06
    sta $8001
    lda #$45
    sta $8000
    lda #$07
    sta $8001
    
    lda #$47
    sta $8000
    lda #61
    sta $8001

    lda #$46
    sta $8000
    lda #0
    sta $8001

    lda #$00
    sta $2003
    lda #$02
    sta $4014

    lda $2002
    lda #$20
    sta $2006
    lda #$00
    sta $2006
    ldx #$10            
    ldy #$00
    lda #$20            
clear_vram:
    sta $2007
    iny
    bne clear_vram
    dex
    bne clear_vram

    lda $2002
    lda #$23
    sta $2006
    lda #$C0
    sta $2006
    ldx #$40            
    lda #$00
clear_attr:
    sta $2007
    dex
    bne clear_attr

    ; 双缓冲加载主字库
    lda $2002
    lda #$00
    sta $2006
    sta $2006
    jsr copy_static_font
    lda $2002
    lda #$10
    sta $2006
    lda #$00
    sta $2006
    jsr copy_static_font

    ; 调色板
    lda $2002
    lda #$3F
    sta $2006
    lda #$00
    sta $2006
    ldx #$00
load_palette:
    lda palette_data, x
    sta $2007
    inx
    cpx #$20
    bne load_palette

    ; 装载手工精调 Nametable
    lda $2002
    lda #$20
    sta $2006
    lda #$00
    sta $2006
    lda #<main_nametable_data
    sta $30
    lda #>main_nametable_data
    sta $31
    ldx #4
    ldy #0
load_nt:
    lda ($30), y
    sta $2007
    iny
    bne load_nt
    inc $31
    dex
    bne load_nt

    jsr ClearTime
    
    lda #%10000000
    sta $2000
    lda $2002
    lda #$00
    sta $2005
    sta $2005
    
    cli
    
    lda #0          
    sta $1C         ; 设置初始为 Standby
    jmp PlayCurrent

copy_static_font:
    lda #<main_font_data
    sta $30
    lda #>main_font_data
    sta $31
    ldx #$10            
    ldy #$00
@loop:
    lda ($30), y
    sta $2007
    iny
    bne @loop
    inc $31
    dex
    bne @loop
    rts

MenuLoop:
    lda $0E         
@WaitQuietly:
    cmp $0E         
    beq @WaitQuietly
    
    ; ====== 收集手柄熵源增强随机性 ======
    lda $16
    beq @SkipEntropy
    eor $0E
    clc
    adc $14
    sta $14
@SkipEntropy:
    ; ====================================
    
    lda $03
    bne @HandleMode
    jmp CheckInput

@HandleMode:
    lda #0
    sta $03             

    lda $11
    cmp #0
    beq @ModeSeq
    cmp #1
    beq @ModeLoopAll
    cmp #2
    beq @ModeSingle
    cmp #3
    beq @ModeSingleLoop
    jmp @ModeRandom

@ModeSeq:
    inc $10
    lda $10
    cmp #{TRACK_COUNT}
    bcc @DoPlayNextSeq
    
    ; ===== ★ 核心修复：回到第一首，刷新全量 UI 并待机 =====
    lda #0
    sta $10             ; 1. 播放游标归 0 (回到第一首歌)
    sta $1C             ; 2. 强制将系统状态设为 0 (待机)
    jmp PlayCurrent     ; 3. 借用起跑函数刷新 UI。由于此时 $1C 为 0，系统会画完画面后自动拦截发声！
    ; ========================================================
    
@DoPlayNextSeq:
    jmp PlayCurrent

@ModeLoopAll:
    inc $10
    lda $10
    cmp #{TRACK_COUNT}
    bcc @DoPlayNextLoop
    lda #0
    sta $10
@DoPlayNextLoop:
    jmp PlayCurrent

@ModeSingle:
    jmp PlayFinishedStop

@ModeSingleLoop:
    jmp PlayCurrent

@ModeRandom:
    ; ====== 真·洗牌列表步进 ======
    inc $15
    lda $15
    cmp #{TRACK_COUNT}
    bcc @RandApply
    
    ; 一轮播放完毕，混淆新熵源并重新洗牌
    lda $0E
    eor $14
    sta $14
    jsr generate_shuffle_list
@RandApply:
    ldx $15
    lda $0600, x
    sta $10
    jmp PlayCurrent

PlayFinishedStop:
    lda #0
    sta $1C
    jsr ClearTime
    
    inc $0F
    lda $0E
@WaitV:
    cmp $0E         
    beq @WaitV
    
    jsr BurstUpdateStatus
    
    lda $1F
    beq @use_buf_0s
    lda #%10010000     
    bne @applys
@use_buf_0s:
    lda #%10000000     
@applys:
    sta $2000
    
    lda $2002
    lda #0
    sta $2005
    sta $2005
    dec $0F
    jmp CheckInput

CheckInput:
    jsr ReadPad

CheckLeft:
    lda $16
    and #%00000010
    bne @LeftPressed
    jmp CheckRight
@LeftPressed:
    lda $17
    and #%00000010
    beq @LeftAction
    jmp CheckRight
@LeftAction:
    lda $1C
    cmp #1
    bne @DoLeftSwitch
    lda $1D
    bne @SkipSwitch
@DoLeftSwitch:
    lda $11
    cmp #4
    beq @RandomPrev
    lda $10
    bne +
    lda #{TRACK_COUNT}
    sta $10
+   dec $10
    jmp ExecuteSwitch
@RandomPrev:
    lda $15
    bne +
    lda #{TRACK_COUNT}
    sta $15
+   dec $15
    ldx $15
    lda $0600, x
    sta $10
    jmp ExecuteSwitch
@SkipSwitch:
    jmp CheckRight

CheckRight:
    lda $16
    and #%00000001
    bne @RightPressed
    jmp CheckUp
@RightPressed:
    lda $17
    and #%00000001
    beq @RightAction
    jmp CheckUp
@RightAction:
    lda $1C
    cmp #1
    bne @DoRightSwitch
    lda $1D
    bne @SkipSwitchR
@DoRightSwitch:
    lda $11
    cmp #4
    beq @RandomNext
    inc $10
    lda $10
    cmp #{TRACK_COUNT}
    bcc +
    lda #0
    sta $10
+   jmp ExecuteSwitch
@RandomNext:
    inc $15
    lda $15
    cmp #{TRACK_COUNT}
    bcc +
    jsr generate_shuffle_list
+   ldx $15
    lda $0600, x
    sta $10
    jmp ExecuteSwitch
@SkipSwitchR:
    jmp CheckUp

CheckUp:
    lda $16
    and #%00001000
    bne @UpPressed
    jmp CheckDown
@UpPressed:
    lda $17
    and #%00001000
    beq @UpAction
    jmp CheckDown
@UpAction:
    lda $1C
    cmp #1
    bne @DoUpSwitch
    lda $1D
    bne @SkipSwitchU

@DoUpSwitch:
    lda $11
    cmp #4
    beq @RandomUp
    ldy #10
-   lda $10
    bne +
    lda #{TRACK_COUNT}
    sta $10
+   dec $10
    dey
    bne -
    jmp ExecuteSwitch
@RandomUp:
    lda $15             ; ★ 砍掉 Y 循环，改为洗牌列表中只减 1 次 (同向左)
    bne +
    lda #{TRACK_COUNT}
    sta $15
+   dec $15
    ldx $15
    lda $0600, x
    sta $10
    jmp ExecuteSwitch

@SkipSwitchU:
    jmp CheckDown

CheckDown:
    lda $16
    and #%00000100
    bne @DownPressed
    jmp CheckMode
@DownPressed:
    lda $17
    and #%00000100
    beq @DownAction
    jmp CheckMode
@DownAction:
    lda $1C
    cmp #1
    bne @DoDownSwitch
    lda $1D
    bne @SkipSwitchD

@DoDownSwitch:
    lda $11
    cmp #4
    beq @RandomDown
    ldy #10
-   inc $10
    lda $10
    cmp #{TRACK_COUNT}
    bcc +
    lda #0
    sta $10
+   dey
    bne -
    jmp ExecuteSwitch
@RandomDown:
    inc $15             ; ★ 砍掉 Y 循环，改为洗牌列表中只加 1 次 (同向右)
    lda $15
    cmp #{TRACK_COUNT}
    bcc +
    jsr generate_shuffle_list  ; ★ 触底反弹：如果顺势按到底了，重新洗牌
+   ldx $15
    lda $0600, x
    sta $10
    jmp ExecuteSwitch
@SkipSwitchD:
    jmp CheckMode

CheckMode:
    lda $16
    and #%00100000
    bne @ModePressed
    jmp CheckB
@ModePressed:
    lda $17
    and #%00100000
    beq @ModeAction
    jmp CheckB
@ModeAction:
    inc $11
    lda $11
    cmp #5
    bcc @CheckInitRandom
    lda #0
    sta $11
@CheckInitRandom:
    lda $11
    cmp #4
    bne @ModeSave
    
    ; 刚切入随机模式，立即生成洗牌序列，并锚定当前曲目
    jsr generate_shuffle_list
    ldx #0
@find_loop:
    lda $0600, x
    cmp $10
    beq @found
    inx
    cpx #{TRACK_COUNT}
    bne @find_loop
@found:
    stx $15

@ModeSave:
    inc $0F
    lda $0E
@WaitVMode:
    cmp $0E
    beq @WaitVMode
    
    jsr BurstUpdateModeText
    
    lda $1F
    beq @use_buf_0m
    lda #%10010000     
    bne @applym
@use_buf_0m:
    lda #%10000000     
@applym:
    sta $2000
    
    lda $2002
    lda #0
    sta $2005
    sta $2005
    dec $0F

    jmp MenuLoop

CheckB:
    lda $16
    and #%01000000
    bne @BPressed
    jmp CheckA
@BPressed:
    lda $17
    and #%01000000
    beq @BAction
    jmp CheckA
@BAction:
    lda #0          
    sta $1C
    lda #0
    sta $4015
    jsr ClearTime
    
    inc $0F
    lda $0E
@WaitVB:
    cmp $0E
    beq @WaitVB
    
    jsr BurstUpdateStatus
    
    lda $1F
    beq @use_buf_0b
    lda #%10010000     
    bne @applyb
@use_buf_0b:
    lda #%10000000     
@applyb:
    sta $2000
    
    lda $2002
    lda #0
    sta $2005
    sta $2005
    dec $0F
    jmp MenuLoop

CheckA:
    lda $16
    and #%10000000
    bne @APressed
    jmp EndInput
@APressed:
    lda $17
    and #%10000000
    beq @AAction
    jmp EndInput
@AAction:
    lda $1E
    bne @SkipA          
    lda #30
    sta $1E             

    lda $1C
    cmp #1
    beq @DoPause
    cmp #2
    beq @DoResume
    
    lda #1
    sta $1C
    jmp PlayCurrent

@DoPause:
    lda #2
    sta $1C
    lda #0
    sta $4015
    
    inc $0F
    lda $0E
@WaitVP:
    cmp $0E
    beq @WaitVP
    
    jsr BurstUpdateStatus
    
    lda $1F
    beq @use_buf_0p
    lda #%10010000     
    bne @applyp
@use_buf_0p:
    lda #%10000000     
@applyp:
    sta $2000
    
    lda $2002
    lda #0
    sta $2005
    sta $2005
    dec $0F
    jmp MenuLoop

@DoResume:
    lda #1
    sta $1C
    
    inc $0F
    lda $0E
@WaitVR:
    cmp $0E
    beq @WaitVR
    
    jsr BurstUpdateStatus
    
    lda $1F
    beq @use_buf_0r
    lda #%10010000     
    bne @applyr
@use_buf_0r:
    lda #%10000000     
@applyr:
    sta $2000
    
    lda $2002
    lda #0
    sta $2005
    sta $2005
    dec $0F
    jmp ResumePlay

@SkipA:
    jmp EndInput

EndInput:
    jmp MenuLoop

ExecuteSwitch:
    lda $1C
    cmp #1
    bne @SetStandby
    lda #30         
    sta $1D
    jmp PlayCurrent
@SetStandby:
    lda #0          
    sta $1C
    jmp PlayCurrent

; ===================================================
; ★ 起跑与极速安全真·双缓冲
; ===================================================
PlayCurrent:
    lda #0
    sta $4015
    sta $03

    inc $0F         
    
    jsr map_font_chunk
    jsr copy_dynamic_font
    
    lda $0E
@WaitBurstV1:
    cmp $0E
    beq @WaitBurstV1
    
    jsr calc_track_number_tiles
    jsr dump_track_number
    jsr calc_total_time_tiles
    jsr dump_total_time
    jsr BurstUpdateStatus
    jsr BurstUpdateModeText
    
    lda $1F
    eor #$01
    sta $1F
    
    beq @use_buf_0
    lda #%10010000     
    bne @apply_ctrl
@use_buf_0:
    lda #%10000000     
@apply_ctrl:
    sta $2000       
    lda #0
    sta $2005
    sta $2005
    
    jsr advance_to_audio_chunk
	
	jsr ClearTime
	
	lda #$0A
    sta $2001
    
    lda $1C
    cmp #1
    beq @DoStart
    
    dec $0F
    jmp MenuLoop    
    
@DoStart:
    lda #$0A
    sta $2001
    lda #0
    sta $01
    
    jsr $0380
    lda #$47
    sta $8000
    lda #61         
    sta $8001
    
    dec $0F
    jmp BootDPCM

ResumePlay:
    lda #0
    sta $01
    jmp BootDPCM

BootDPCM:
    lda #$46
    sta $8000
    lda $00
    sta $8001
    
    lda $01
    beq @NormalC
    lda #$40
    bne @NormalS
@NormalC:
    lda #0
@NormalS:
    sta $4012
    lda #$FF
    sta $4013
    
    lda #DPCM_RATE
    ora #$80
    sta $4010
    lda #$1F
    sta $4015
    jmp MenuLoop

; ===================================================
; ★ IRQ: 双重终点拦截
; ===================================================
AudioIRQ:
    pha
    txa
    pha
    tya
    pha
    
    lda $4015
    and #$80
    beq NotDPCM
    
    inc $01
    lda $01
    cmp #2
    bcc NextBlock
    
    lda #0
    sta $01
    inc $00

    lda $02
    cmp $12
    bne @CheckCross
    lda $00
    cmp $13
    beq TrackFinished
    
@CheckCross:
    lda $00
    cmp #61         
    bcc NextBlock

CrossBank:
    jmp $0300

TrackFinished:
    lda #1
    sta $03     
    lda #0
    sta $4015   
    jmp NotDPCM

NextBlock:
    lda #$46
    sta $8000
    lda $00
    sta $8001
    
    lda $01
    beq @NormalC
    lda #$40
    bne @NormalS
@NormalC:
    lda #0
@NormalS:
    sta $4012
    lda #$FF
    sta $4013
    
    lda #DPCM_RATE
    ora #$80
    sta $4010
    lda #$1F
    sta $4015

NotDPCM:
    pla
    tay
    pla
    tax
    pla
    rti

ReturnFromTramp:
    lda #$47
    sta $8000
    lda #61
    sta $8001

    lda $02
    cmp $12
    bne @TrampResume
    lda $00
    cmp $13
    beq TrackFinished_FromTramp
    
@TrampResume:
    lda #$46
    sta $8000
    lda $00
    sta $8001
    
    lda $01
    beq @TrampC
    lda #$40
    bne @TrampS
@TrampC:
    lda #0
@TrampS:
    sta $4012
    lda #$FF
    sta $4013
    
    lda #DPCM_RATE
    ora #$80
    sta $4010
    lda #$1F
    sta $4015
    jmp NotDPCM     

TrackFinished_FromTramp:
    lda #1
    sta $03
    lda #0
    sta $4015
    jmp NotDPCM

; ===================================================
; ★ RAM 换页计算蹦床 ($0300)
; ===================================================
TrampData:
    inc $02         
    lda #0
    sta $00         
    sta $01         

    lda $04
    clc
    adc #$20
    sta $04
    lda $05
    adc #0          
    sta $05
    
TrampApply:
    lda #$00        
    sta $2000       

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
    sta $5005
    lda #$14
    sta $5006
    lda #$0B        
    sta $5007

    lda $1F
    beq @tr_use_buf_0
    lda #%10010000     
    bne @tr_apply
@tr_use_buf_0:
    lda #%10000000     
@tr_apply:
    sta $2000
    jmp ReturnFromTramp
TrampEnd:

; ===================================================
; ★ RAM 安全换页函数 ($0380)
; ===================================================
SafeSwitchData:
    lda #$00        
    sta $2000       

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
    sta $5005
    lda #$14
    sta $5006
    lda #$0B        
    sta $5007

    lda $1F
    beq @sw_use_buf_0
    lda #%10010000     
    bne @sw_apply
@sw_use_buf_0:
    lda #%10000000     
@sw_apply:
    sta $2000 
    rts
SafeSwitchEnd:

; ===================================================
; 子程序：地址映射与数据拷贝
; ===================================================
map_font_chunk:
    ldx $10
    lda toc_start_sbk, x
    sta $02
    lda toc_start_sub, x
    sta $00
    lda toc_end_sbk, x
    sta $12
    lda toc_end_sub, x
    sta $13

    lda $02
    sta $18
    lda #0
    sta $05
    lda $18
    asl a
    rol $05
    asl a
    rol $05
    asl a
    rol $05
    asl a
    rol $05
    asl a
    rol $05
    sta $04
    jsr $0380

    lda #$47
    sta $8000
    lda #61         
    sta $8001
    lda #$46
    sta $8000
    lda $00
    sta $8001
    rts

copy_dynamic_font:
    lda $1F
    beq @dest_hidden_1000
    lda #$0A        ; ★ 修复：高八位改为 $0A (起始 Tile 是 $AE，地址为 $0AE0)
    bne @set_ppu_dest
@dest_hidden_1000:
    lda #$1A        ; ★ 修复：后台缓冲对应高八位改为 $1A
@set_ppu_dest:
    sta $32
    lda #$E0        ; ★ 修复：低八位改为 $E0 严丝合缝
    sta $33

    lda #$00
    sta $40
    lda #$C0
    sta $41

    ldx #10         
@chunk_loop:
    lda $0E
@wait_v:
    cmp $0E
    beq @wait_v

    lda $2002
    lda $32
    sta $2006
    lda $33
    sta $2006

    ldy #0
@copy_128:
    lda ($40), y
    sta $2007
    iny
    lda ($40), y
    sta $2007
    iny
    lda ($40), y
    sta $2007
    iny
    lda ($40), y
    sta $2007
    iny
    cpy #128
    bne @copy_128

    clc
    lda $40
    adc #128
    sta $40
    bcc @skip_inc_h
    inc $41
@skip_inc_h:
    clc
    lda $33
    adc #128
    sta $33
    bcc @skip_inc_dest_h
    inc $32
@skip_inc_dest_h:

    lda $1F
    beq @use_buf_0
    lda #%10010000
    bne @apply
@use_buf_0:
    lda #%10000000
@apply:
    sta $2000
    lda #0
    sta $2005
    sta $2005

    dex
    bne @chunk_loop
    rts

advance_to_audio_chunk:
    inc $00
    lda $00
    cmp #61
    bcc @no_sub_cross
    lda #0
    sta $00
    inc $02
    
    lda $02
    sta $18
    lda #0
    sta $05
    lda $18
    asl a
    rol $05
    asl a
    rol $05
    asl a
    rol $05
    asl a
    rol $05
    asl a
    rol $05
    sta $04
@no_sub_cross:
    rts

calc_track_number_tiles:
    lda $10
    clc
    adc #$01
    ldx #0
@tens1:
    cmp #10
    bcc @tens1_done
    sbc #10
    inx
    jmp @tens1
@tens1_done:
    ldy digit_tiles, x
    sty $34
    iny
    sty $35
    tax
    ldy digit_tiles, x
    sty $36
    iny
    sty $37

    lda #{TRACK_COUNT}
    ldx #0
@tens2:
    cmp #10
    bcc @tens2_done
    sbc #10
    inx
    jmp @tens2
@tens2_done:
    ldy digit_tiles, x
    sty $38
    iny
    sty $39
    tax
    ldy digit_tiles, x
    sty $3A
    iny
    sty $3B
    rts

dump_track_number:
    lda #$21
    sta $2006
    lda #$A9
    sta $2006
    lda $34
    sta $2007
    lda $36
    sta $2007
    lda #$00            
    sta $2007
    lda #$18            
    sta $2007
    lda #$00            
    sta $2007
    lda $38
    sta $2007
    lda $3A
    sta $2007

    lda #$21
    sta $2006
    lda #$C9
    sta $2006
    lda $35
    sta $2007
    lda $37
    sta $2007
    lda #$00            
    sta $2007
    lda #$19            
    sta $2007
    lda #$00            
    sta $2007
    lda $39
    sta $2007
    lda $3B
    sta $2007
    rts

calc_total_time_tiles:
    ldx $10
    lda track_total_m, x
    ldx #0
@m_tens:
    cmp #10             
    bcc @m_tens_done
    sbc #10
    inx
    jmp @m_tens
@m_tens_done:
    ldy digit_tiles, x  
    sty $34
    iny
    sty $35
    tax
    ldy digit_tiles, x  
    sty $36
    iny
    sty $37

    ldx $10
    lda track_total_s, x
    ldx #0
@s_tens:
    cmp #10
    bcc @s_tens_done
    sbc #10
    inx
    jmp @s_tens
@s_tens_done:
    ldy digit_tiles, x  
    sty $38
    iny
    sty $39
    tax
    ldy digit_tiles, x  
    sty $3A
    iny
    sty $3B
    rts

dump_total_time:
    lda #$21
    sta $2006
    lda #$6E
    sta $2006
    lda #$00    
    sta $2007
    lda #$18    
    sta $2007
    lda #$00    
    sta $2007
    lda $34     
    sta $2007
    lda $36     
    sta $2007
    lda #$16    
    sta $2007
    lda $38     
    sta $2007
    lda $3A     
    sta $2007

    lda #$21
    sta $2006
    lda #$8E
    sta $2006
    lda #$00    
    sta $2007
    lda #$19    
    sta $2007
    lda #$00    
    sta $2007
    lda $35     
    sta $2007
    lda $37     
    sta $2007
    lda #$17    
    sta $2007
    lda $39     
    sta $2007
    lda $3B     
    sta $2007
    rts

BurstUpdateStatus:
    lda $1C
    asl a
    asl a
    asl a
    asl a       
    tax
    
    lda #$21
    sta $2006
    lda #$E9        
    sta $2006
    ldy #8
-   lda stat_tile_data, x
    sta $2007
    inx
    dey
    bne -
    
    lda #$22
    sta $2006
    lda #$09        
    sta $2006
    ldy #8
-   lda stat_tile_data, x
    sta $2007
    inx
    dey
    bne -
    rts

BurstUpdateModeText:
    lda $11
    asl a
    asl a
    asl a
    asl a
    tax 
    
    lda #$22
    sta $2006
    lda #$29        
    sta $2006
    ldy #8
-   lda mode_tile_data, x
    sta $2007
    inx
    dey
    bne -
    
    lda #$22
    sta $2006
    lda #$49        
    sta $2006
    ldy #8
-   lda mode_tile_data, x
    sta $2007
    inx
    dey
    bne -
    rts

; =========================================================
; ★ 8位真随机数发生器 (Galois LFSR) 与 Fisher-Yates 洗牌引擎
; =========================================================
get_random:
    lda $14
    bne @do_lfsr
    lda $0E         ; 种子耗尽兜底
    bne @set_seed
    lda #$A5
@set_seed:
    sta $14
@do_lfsr:
    lsr a           ; Galois LFSR 移位法
    bcc @no_eor
    eor #$B4        ; 多项式 $B4，数学保证 255 次无重复满周期！
@no_eor:
    sta $14
    rts

generate_shuffle_list:
    ldx #0
@init_loop:         ; 1. 初始化顺序序列
    txa
    sta $0600, x
    inx
    cpx #{TRACK_COUNT}
    bne @init_loop
    
    lda #{TRACK_COUNT}
    cmp #2
    bcc @done       ; 防呆：如果只有1首或0首歌，跳出防卡死

    ldx #{TRACK_COUNT}
    dex             ; 此时 X 就是 TRACK_COUNT - 1
@shuffle_loop:
@roll:
    jsr get_random
    and mask_table, x   ; 动态查表生成完美掩码
    sta $1A             ; 存入随机缓存
    txa
    cmp $1A             
    bcc @roll           ; 如果上限 < 抽出的数，越界重抽
    
    ldy $1A             
    lda $0600, x        ; 内存交换
    pha
    lda $0600, y
    sta $0600, x
    pla
    sta $0600, y
    
    dex
    bne @shuffle_loop
@done:
    lda #0
    sta $15             ; 洗牌完成，归零洗牌指针
    rts

; =====================================================================
; 动态区间掩码速查表 (完美规避 TRACK_COUNT_MINUS_1 宏替换需求)
; =====================================================================
mask_table:
    .byte $00, $01, $03, $03, $07, $07, $07, $07
    .byte $0F, $0F, $0F, $0F, $0F, $0F, $0F, $0F
    .dsb 16, $1F
    .dsb 32, $3F
    .dsb 64, $7F

; ===================================================
; NMI 中断工具
; ===================================================
NMI:
    pha
    txa
    pha
    tya
    pha

    inc $0E         

    ; ====== ★ 新增：NMI 全局真随机熵源混淆 ======
    lda $16         ; 读取当前真实手柄按键状态
    beq @SkipNMIEntropy
    eor $0E         ; 与 VBlank 计数器进行异或缠结
    clc
    adc $14         ; 累加到全局随机种子 $14
    sta $14
@SkipNMIEntropy:
    ; =============================================

    lda $1E
    beq @SkipACool
    dec $1E
@SkipACool:

    lda $1C
    cmp #1
    bne @SkipCooldown
    lda $1D
    beq @SkipCooldown
    dec $1D
@SkipCooldown:

    lda $1C
    cmp #1
    bne @CheckUpdate

    inc $06
    lda $06
    cmp #60
    bne @CheckUpdate
    lda #0
    sta $06

    inc $0D         

    inc $07         
    lda $07
    cmp #10
    bne @CheckUpdate
    lda #0
    sta $07

    inc $08         
    lda $08
    cmp #6
    bne @CheckUpdate
    lda #0
    sta $08

    inc $09         
    lda $09
    cmp #10
    bne @CheckUpdate
    lda #0
    sta $09

    inc $0A         
    lda $0A
    cmp #6
    bne @CheckUpdate
    lda #0
    sta $0A

    inc $0B         
    lda $0B
    cmp #10
    bne @CheckUpdate
    lda #0
    sta $0B
    
    inc $0C         

@CheckUpdate:
    lda $0F         
    beq @CheckTimer   
    jmp @EndNMI       

@CheckTimer:
    lda $0D         
    bne @DoDraw       
    jmp @EndNMI       

@DoDraw:
    lda #0
    sta $0D

    lda $2002
    lda #$21
    sta $2006
    lda #$69        
    sta $2006

    ldx $0A 
    lda digit_tiles, x
    sta $2007
    ldx $09 
    lda digit_tiles, x
    sta $2007
    lda #$16
    sta $2007
    ldx $08 
    lda digit_tiles, x
    sta $2007
    ldx $07 
    lda digit_tiles, x
    sta $2007

    lda #$21
    sta $2006
    lda #$89
    sta $2006

    ldx $0A
    lda digit_tiles, x
    clc
    adc #1
    sta $2007
    ldx $09
    lda digit_tiles, x
    clc
    adc #1
    sta $2007
    lda #$17
    sta $2007
    ldx $08
    lda digit_tiles, x
    clc
    adc #1
    sta $2007
    ldx $07
    lda digit_tiles, x
    clc
    adc #1
    sta $2007

    lda $1F
    beq @use_buf_0t
    lda #%10010000     
    bne @apply_t
@use_buf_0t:
    lda #%10000000     
@apply_t:
    sta $2000
    
    lda $2002
    lda #0
    sta $2005
    sta $2005

@EndNMI:
    pla
    tay
    pla
    tax
    pla
    rti

ReadPad:
    lda $16
    sta $17

@SafeRead:
    jsr @ReadOnce
    lda $19
    sta $18
    jsr @ReadOnce
    lda $19
    cmp $18
    bne @SafeRead
    sta $16
    rts

@ReadOnce:
    lda #$01
    sta $4016
    lda #$00
    sta $4016
    ldx #$08
    lda #$00
    sta $19
-   lda $4016
    lsr a
    rol $19
    dex
    bne -
    rts

ClearTime:
    lda #0
    sta $06
    sta $07
    sta $08
    sta $09
    sta $0A
    sta $0B
    sta $0C
    inc $0D
    rts

    .pad $FFFA, $FF
    .dw NMI, Reset, AudioIRQ