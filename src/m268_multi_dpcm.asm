; ==============================================================================
; m268_multi_dpcm.asm - Mapper 268 中文动态字模 [完美修复版]
; ==============================================================================
.base $E000
CodeStart:

; === 由 Python 脚本动态注入的参数 ===
TOTAL_BLOCKS = {TOTAL_BLOCKS}
MAX_SONGS    = {MAX_SONGS}
DPCM_RATE    = {DPCM_RATE}
; ======================================

CurrentSong      = $80
CurrentOuterBank = $81
CurrentInnerBank = $82
PlayDmcAddr      = $83
BanksPlayedL     = $84
BanksPlayedH     = $85
TotalBanksL      = $86
TotalBanksH      = $87

PlayState        = $88  
RequestNextSong  = $89
PlayMode         = $8B  

ActionReq        = $8C  

Joypad1          = $90
Joypad1_Old      = $91
Joypad1_Pressed  = $92
InputCooldown    = $93
RANDOM_SEED      = $94
SHUFFLE_INDEX    = $95

TimerMinutes     = $10
TimerSeconds     = $11
TimerFrames      = $12
TotalMinutes     = $13  
TotalSeconds     = $14  

UI_Update_Time   = $15
UI_Update_Status = $16
UI_Update_Mode   = $18
UI_Update_Track  = $1C  ; ★ 新增：切歌 UI 更新标志

BUFFER_STATE     = $19  
PPU_ADDR_DEST_H  = $1A
PPU_ADDR_DEST_L  = $1B
NmiCounter 		 = $1D
NmiPause         = $1E

TileTemp0 = $20
TileTemp1 = $21
TileTemp2 = $22
TileTemp3 = $23
TileTemp4 = $24
TileTemp5 = $25
TileTemp6 = $26
TileTemp7 = $27

TrampolineCode:
    STA $6000
    STA $6000       
    STY $6001
    STY $6001       
    NOP             
    NOP
    RTS
TrampolineEnd:

ResetProcess:
    SEI                 
    CLD                 
    LDX #$FF
    TXS                 

    LDA #$00      
    STA $2000
    STA $2001
    STA $4010
    STA $4015           
    
    LDA #$03            
    STA $00             
PowerStabilizeOuter:
    LDY #$00            
PowerStabilizeMiddle:
    LDX #$00            
PowerStabilizeInner:
    DEX                 
    BNE PowerStabilizeInner 
    DEY                 
    BNE PowerStabilizeMiddle
    DEC $00             
    BNE PowerStabilizeOuter

    LDA #$40
    STA $4017           
    STA $4011

    LDA #$00
    STA $2000
    STA $2001
    
WaitVblank1:
    BIT $2002
    BPL WaitVblank1
WaitVblank2:
    BIT $2002
    BPL WaitVblank2
      
RamInit:
    LDX #$00
    TXA
    STA $00
    STA $01
    LDY #$00
RamInitSet:
    STA ($00),Y
    INY
    BNE RamInitSet
    INC $01
    INX
    CPX #$08
    BCC RamInitSet

    LDX #$00
CopyTrampoline:
    LDA TrampolineCode, X
    STA $0300, X
    INX
    CPX #(TrampolineEnd - TrampolineCode)
    BNE CopyTrampoline

    LDA #$00
    STA $A001
    STA $6000
    STA $6001
    STA $6003
    LDA #$01
    STA $A000

    LDA #$00
    STA $8000
    LDA #$00
    STA $8001
    LDA #$01
    STA $8000
    LDA #$02
    STA $8001
    LDA #$02
    STA $8000
    LDA #$04
    STA $8001
    LDA #$03
    STA $8000
    LDA #$05
    STA $8001
    LDA #$04
    STA $8000
    LDA #$06
    STA $8001
    LDA #$05
    STA $8000
    LDA #$07
    STA $8001

    LDX #$00
    LDA Table6000, X
    LDY Table6001, X
    JSR $0300

    LDA #$00
    STA $2006
    STA $2006
    LDX #$20
    LDY #$00
    TYA
ClearVRAM:
    STA $2007
    INY
    BNE ClearVRAM
    DEX
    BNE ClearVRAM

    JSR CopyMainFontTo0
    JSR CopyMainFontTo1
    LDA #0
    STA BUFFER_STATE
    
    LDA #$3F
    STA $2006
    LDA #$00
    STA $2006
    LDX #$00
PaletteClearSet:
    LDA PaletteData,X
    STA $2007
    INX
    CPX #$20
    BCC PaletteClearSet
    
    JSR ClearScreen
    JSR DrawStaticUI

    LDA #$00
    STA CurrentSong
    STA PlayState
    STA TotalMinutes
    STA TotalSeconds
    STA PlayMode
    
; ★ 修复 3: 开机强行预加载第一首歌的字模，避免开机白板
    LDX CurrentSong
    LDA Table_Outer, X
    STA CurrentOuterBank
    LDA Table_Inner, X
    STA CurrentInnerBank
    LDX CurrentOuterBank
    LDA Table6000, X
    LDY Table6001, X
    JSR $0300
    
    ; ==== ★ 核心修复：破解开机死锁 ====
    LDA #%10000000
    STA $2000
    ; ==================================

    JSR LoadDynamicFontCN
    JSR CalcCursorTime
    
	; ▼▼▼ 新增：开机初始化随机化与洗牌 ▼▼▼
    LDA #$A5
    STA RANDOM_SEED
    LDA #0
    STA SHUFFLE_INDEX
    JSR generate_shuffle_list
    ; ▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲
	
    ; ==== ★ 补充开机状态翻转和解锁 NMI ====
    LDA BUFFER_STATE
    EOR #$01
    STA BUFFER_STATE
    LDA #0
    STA NmiPause
    ; =======================================
    
    ; 通知 NMI 画出所有开机界面
    LDA #$01
    STA UI_Update_Track
    STA UI_Update_Status
    STA UI_Update_Mode
    STA UI_Update_Time

    ; 打开屏幕显示
    LDA #$0A
    STA $2001

    CLI

MainLoop:
    LDA RequestNextSong
    BEQ +
    LDA #$00
    STA RequestNextSong
    JMP HandleAutoNext
+   
    LDA ActionReq
    BNE +
    JMP MainLoop
+
    CMP #1
    BNE +
    JMP Act_PlayPause
+   CMP #2
    BNE +
    JMP Act_Stop
+   CMP #3
    BNE +
    JMP Act_Next
+   CMP #4
    BNE +
    JMP Act_Prev
+   CMP #5
    BNE +
    JMP Act_Next10
+   CMP #6
    BNE +
    JMP Act_Prev10
+   CMP #7
    BNE +
    JMP Act_Mode
+
    LDA #0
    STA ActionReq
    JMP MainLoop

Act_PlayPause:
    LDA #0
    STA ActionReq
    LDA PlayState
    CMP #1
    BEQ +
    CMP #0
    BEQ ++
    JSR ResumePlayback
    JMP MainLoop
++  
    ; ★ 修复：如果是待机状态按下A，必须先将状态设为播放(01)，再去加载新歌！
    LDA #$01
    STA PlayState
    JMP PlayNewTrack
+   JSR PausePlayback
    JMP MainLoop
	
Act_Stop:
    LDA #0
    STA ActionReq
    JSR StandbyPlayback
    JMP MainLoop

Act_Next:
    LDA #0
    STA ActionReq
    LDA PlayMode
    CMP #4
    BEQ @RandomNext

    ; --- 正常的下一首逻辑 ---
    INC CurrentSong
    LDA CurrentSong
    CMP #MAX_SONGS
    BCC +
    LDA #0
    STA CurrentSong
+   JMP PlayNewTrack

@RandomNext:
    INC SHUFFLE_INDEX
    LDA SHUFFLE_INDEX
    CMP #MAX_SONGS
    BCC +
    JSR generate_shuffle_list
+   LDX SHUFFLE_INDEX
    LDA $0600, X
    STA CurrentSong
    JMP PlayNewTrack

Act_Prev:
    LDA #0
    STA ActionReq
    LDA PlayMode
    CMP #4
    BEQ @RandomPrev

    ; --- 正常的上一首逻辑 ---
    LDA CurrentSong
    BEQ +
    DEC CurrentSong
    JMP PlayNewTrack
+   LDA #MAX_SONGS
    SEC
    SBC #1
    STA CurrentSong
    JMP PlayNewTrack

@RandomPrev:
    LDA SHUFFLE_INDEX
    BNE +
    LDA #MAX_SONGS
    STA SHUFFLE_INDEX
+   DEC SHUFFLE_INDEX
    LDX SHUFFLE_INDEX
    LDA $0600, X
    STA CurrentSong
    JMP PlayNewTrack

Act_Next10:
    LDA #0
    STA ActionReq
    LDA CurrentSong
    CLC
    ADC #10
    CMP #MAX_SONGS
    BCC +
    LDA CurrentSong
-   CMP #10
    BCC +
    SBC #10
    JMP -
+   STA CurrentSong
    JMP PlayNewTrack

Act_Prev10:
    LDA #0
    STA ActionReq
    LDA CurrentSong
    SEC
    SBC #10
    BCS +
    LDA CurrentSong
-   STA $00
    CLC
    ADC #10
    CMP #MAX_SONGS
    BCC -
    LDA $00
+   STA CurrentSong
    JMP PlayNewTrack

Act_Mode:
    LDA #0
    STA ActionReq
    INC PlayMode
    LDA PlayMode
    CMP #5          ; ★ 修复：允许 5 个模式 (0~4)
    BCC +
    LDA #0
    STA PlayMode
+   
    ; ▼▼▼ 新增：刚切入随机模式时，立即洗牌并锚定当前曲目防重 ▼▼▼
    LDA PlayMode
    CMP #4
    BNE @ModeSave
    JSR generate_shuffle_list
    LDX #0
@find_loop:
    LDA $0600, X
    CMP CurrentSong
    BEQ @found
    INX
    CPX #MAX_SONGS
    BNE @find_loop
@found:
    STX SHUFFLE_INDEX
@ModeSave:
    ; ▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲
    LDA #1
    STA UI_Update_Mode
    JMP MainLoop

HandleAutoNext:
    LDA PlayMode
    CMP #0
    BEQ @DoNext
    CMP #1
    BEQ @DoNext
    CMP #2
    BEQ @DoStop
    CMP #3
    BEQ @DoSame
    CMP #4
    BEQ @DoRandom
    JMP Act_Next       
@DoNext: JMP Act_Next
@DoStop: JMP Act_Stop
@DoSame: JMP PlayNewTrack
@DoRandom:
    INC SHUFFLE_INDEX
    LDA SHUFFLE_INDEX
    CMP #MAX_SONGS
    BCC +
    JSR generate_shuffle_list
+   LDX SHUFFLE_INDEX
    LDA $0600, X
    STA CurrentSong
    JMP PlayNewTrack

PlayNewTrack:
    JSR CalcCursorTime
    JSR LoadSongLogic
    
    ; ==== ★ 终极无缝爆破刷新 (Burst Update) ====
    ; 此时 NmiPause 依然为 1，NMI 处于静默状态
    LDA NmiCounter
@WaitBurst:
    CMP NmiCounter
    BEQ @WaitBurst
    
    ; ▼▼▼ 仅新增这一行 ▼▼▼
    LDA $2002        ; 读取 $2002，清空 PPU 高低位锁存器，杜绝因 $2006 错位导致的 UI 撕裂
    
    ; 趁着 VBlank 开始的极速安全期，瞬间画完所有变动的 UI
    JSR DrawTrackUI
    JSR DrawStatusUI
    JSR DrawTimeUI
    
    ; UI 画完，瞬间翻转双缓冲！(字模和排版在同一帧完美对齐)
    LDA BUFFER_STATE
    EOR #$01
    STA BUFFER_STATE
    
    ; 立即把新的镜头应用到 PPU
    BEQ @use_buf_0
    LDA #%10010000
    BNE @apply_ctrl
@use_buf_0:
    LDA #%10000000
@apply_ctrl:
    STA $2000
    
    ; 锁定卷轴，杜绝抖动
    LDA #0
    STA $2005
    STA $2005
    
    ; ★ 此时画面已经完美切过去，解锁 NMI 允许后续日常渲染
    STA NmiPause
    
    ; 清空这些标志位，防止 NMI 在下一帧又重复画一遍
    STA UI_Update_Track
    STA UI_Update_Status
    STA UI_Update_Time
    ; ===================================================
    
    JMP MainLoop

CopyMainFontTo0:
    LDA $2002
    LDA #$00
    STA $2006
    STA $2006
    JMP DoCopyFont
CopyMainFontTo1:
    LDA $2002
    LDA #$10
    STA $2006
    LDA #$00
    STA $2006
DoCopyFont:
    LDA #<MainFontData
    STA $00
    LDA #>MainFontData
    STA $01
    LDX #16       
    LDY #0
CopyCHR:
    LDA ($00), Y
    STA $2007
    INY
    BNE CopyCHR
    INC $01
    DEX
    BNE CopyCHR
    RTS

CalcCursorTime:
    LDX CurrentSong
    LDA Table_TimeM, X
    STA TotalMinutes
    LDA Table_TimeS, X
    STA TotalSeconds
    RTS

LoadSongLogic:
	LDA #$00        ; 强行清零 A 寄存器
    STA $4015       ; 瞬间关闭所有声道和 DPCM 播放，消除切歌瞬间的杂音和拖拉感
    LDA $4015       ; 确认读取状态

    LDX CurrentSong
    LDA Table_Outer, X
    STA CurrentOuterBank
    LDA Table_Inner, X
    STA CurrentInnerBank
    LDA Table_TotalL, X
    STA TotalBanksL
    LDA Table_TotalH, X
    STA TotalBanksH

    LDX CurrentOuterBank
    LDA Table6000, X
    LDY Table6001, X
    JSR $0300
    JSR LoadDynamicFontCN

    INC CurrentInnerBank
    LDA CurrentInnerBank
    CMP #63
    BNE +
    LDA #$00
    STA CurrentInnerBank
    INC CurrentOuterBank
    LDX CurrentOuterBank
    LDA Table6000, X
    LDY Table6001, X
    JSR $0300
+   
    LDA #$00
    STA BanksPlayedL
    STA BanksPlayedH
    STA PlayDmcAddr
    STA TimerFrames
    STA TimerSeconds
    STA TimerMinutes

    ; ★ 修复 1-A：更新 UI 标志，但不再无脑强制将 PlayState 设为 1
    LDA #$01
    STA UI_Update_Status
    STA UI_Update_Time

    ; 根据切歌前的状态决定是否自动播放
    LDA PlayState
    CMP #$01       ; 判断切歌前是否为“播放中”
    BNE @SkipPlay  ; 如果不是（暂停/停止），则不触发 DPCM 播放

    JMP TriggerDPCM ; 只有原来在播放，切歌后才继续播放
@SkipPlay:
    LDA #$00
    STA PlayState   ; 强行将非播放状态（如暂停 02）重置为 00 (待机)
    RTS

LoadDynamicFontCN:
    LDA #1
    STA NmiPause    ; ★ 第一步：上锁！拦截 NMI 中的一切耗时操作

    LDA #$06
    STA $8000
    LDA CurrentInnerBank
    STA $8001
    
    LDA BUFFER_STATE
    BEQ @write_to_1
    LDA #$0A        
    BNE @set_dest
@write_to_1:
    LDA #$1A        
@set_dest:
    STA PPU_ADDR_DEST_H
    LDA #$E0
    STA PPU_ADDR_DEST_L

    LDA #$00
    STA $00
    LDA #$80        
    STA $01

    LDX #10         
@chunk_loop:
    LDA NmiCounter
@wait_v:
    CMP NmiCounter
    BEQ @wait_v

    ; ★ 关键修复：必须读取 $2002 清除高低位锁存器，否则地址必错乱！
    LDA $2002

    LDA PPU_ADDR_DEST_H
    STA $2006
    LDA PPU_ADDR_DEST_L
    STA $2006

    LDY #0
@copy_128:
    LDA ($00), Y
    STA $2007
    INY
    LDA ($00), Y
    STA $2007
    INY
    LDA ($00), Y
    STA $2007
    INY
    LDA ($00), Y
    STA $2007
    INY
    CPY #128
    BNE @copy_128

    CLC
    LDA $00
    ADC #128
    STA $00
    BCC @skip_inc_h
    INC $01
@skip_inc_h:

    CLC
    LDA PPU_ADDR_DEST_L
    ADC #128
    STA PPU_ADDR_DEST_L
    BCC @skip_inc_dest_h
    INC PPU_ADDR_DEST_H
@skip_inc_dest_h:

    ; 每帧收尾重置卷轴，防止画面抖动
    LDA BUFFER_STATE
    BEQ @en_buf0
    LDA #%10010000
    BNE @en_apply
@en_buf0:
    LDA #%10000000
@en_apply:
    STA $2000
    LDA #0
    STA $2005
    STA $2005

    DEX
    BNE @chunk_loop
 
    RTS

StandbyPlayback:
    LDA #$00
    STA $4015          
    LDA $4015          
    LDA #$00           ; 设定为状态 00 (待机)
    STA PlayState      
    BEQ SharedStop     ; 强制跳转到下方的 SharedStop

SharedStop:
    STA BanksPlayedL
    STA BanksPlayedH
    STA PlayDmcAddr
    STA TimerFrames
    STA TimerSeconds
    STA TimerMinutes
    
    LDA #$01
    STA UI_Update_Status
    STA UI_Update_Time
    RTS

PausePlayback:
    LDA #$00
    STA $4015  
    LDA $4015        
    LDA #$02
    STA PlayState      
    LDA #$01
    STA UI_Update_Status
    RTS

ResumePlayback:
    LDA #$01
    STA PlayState      
    STA UI_Update_Status
    
    LDX CurrentOuterBank
    LDA Table6000, X
    LDY Table6001, X
    JSR $0300
    JSR TriggerDPCM
    RTS

TriggerDPCM:
    LDA #$46
    STA $8000
    LDA CurrentInnerBank
    STA $8001

    LDA PlayDmcAddr
    CMP #$00
    BNE +
    LDA #$00
    BEQ ++
+   LDA #$40
++  STA $4012
    
    LDA #$FF
    STA $4013
    LDA #DPCM_RATE
    ORA #$80
    STA $4010
    LDA #$1F
    STA $4015
    RTS

ReadJoypad:
    LDA Joypad1
    STA Joypad1_Old
ReadPadLoop:
    LDA #$01
    STA $4016
    LDA #$00
    STA $4016
    LDX #$08
-   LDA $4016
    LSR A
    ROL $00
    DEX
    BNE -

    LDA #$01
    STA $4016
    LDA #$00
    STA $4016
    LDX #$08
-   LDA $4016
    LSR A
    ROL $01
    DEX
    BNE -

    LDA $00
    CMP $01
    BNE ReadPadLoop 
    STA Joypad1
    LDA Joypad1_Old
    EOR #$FF
    AND Joypad1
    STA Joypad1_Pressed
    RTS

NmiProcess:
    PHA
    TXA
    PHA
    TYA
    PHA

    INC NmiCounter
    
    ; ▼▼▼ 新增：收集手柄物理操作时间差作为随机熵源 ▼▼▼
    LDA Joypad1
    BEQ @SkipNMIEntropy
    EOR NmiCounter
    CLC
    ADC RANDOM_SEED
    STA RANDOM_SEED
@SkipNMIEntropy:
    
    ; ★ 核心防御：如果字模正在加载，直接跳过 UI 和手柄操作，瞬间退出！
    LDA NmiPause
    BEQ +
    JMP EndNMI
+

    ; ★ 所有的 UI 强绑定在 NMI 里进行刷新，彻底避免撕裂
    LDA UI_Update_Track
    BEQ +
    JSR DrawTrackUI
    LDA #$00
    STA UI_Update_Track
+
    LDA UI_Update_Status
    BEQ +
    JSR DrawStatusUI
    LDA #$00
    STA UI_Update_Status
+   
    LDA UI_Update_Mode
    BEQ +
    JSR DrawModeUI
    LDA #$00
    STA UI_Update_Mode
+   
    LDA UI_Update_Time
    BEQ +
    JSR DrawTimeUI
    LDA #$00
    STA UI_Update_Time
+   
    ; ==== ★ 核心修复：NMI 结束前，必须根据当前缓冲状态，瞬间翻转屏幕镜头 ====
    LDA BUFFER_STATE
    BEQ @use_buf_0t
    LDA #%10010000
    BNE @apply_t
@use_buf_0t:
    LDA #%10000000
@apply_t:
    STA $2000
    ; ====================================================================

    ; 重置卷轴 (必须在 STA $2000 之后执行)
    LDA #$00
    STA $2005
    STA $2005

    LDA PlayState
    CMP #$01
    BNE CheckInput
    
    INC TimerFrames
    LDA TimerFrames
    CMP #60
    BNE CheckInput
    LDA #0
    STA TimerFrames

    INC TimerSeconds
    LDA TimerSeconds
    CMP #60
    BNE SetTimeFlag
    LDA #0
    STA TimerSeconds
    INC TimerMinutes

SetTimeFlag:
    LDA #1
    STA UI_Update_Time

CheckInput:
    JSR ReadJoypad

    LDA InputCooldown
    BEQ CheckA      
    DEC InputCooldown    
    JMP EndNMI           

CheckA:
    LDA Joypad1_Pressed
    AND #$80
    BEQ CheckB
    LDA #15
    STA InputCooldown
    LDA #1
    STA ActionReq
    JMP EndNMI

CheckB:
    LDA Joypad1_Pressed
    AND #$40
    BEQ CheckRight
    LDA #15
    STA InputCooldown
    LDA #2
    STA ActionReq
    JMP EndNMI

CheckRight:
    LDA Joypad1_Pressed
    AND #$01
    BEQ CheckLeft
    LDA #15
    STA InputCooldown
    LDA #3
    STA ActionReq
    JMP EndNMI

CheckLeft:
    LDA Joypad1_Pressed
    AND #$02
    BEQ CheckDown
    LDA #15
    STA InputCooldown
    LDA #4
    STA ActionReq
    JMP EndNMI

CheckDown:
    LDA Joypad1_Pressed
    AND #$04
    BEQ CheckUp
    LDA #15
    STA InputCooldown
    LDA #5
    STA ActionReq
    JMP EndNMI

CheckUp:
    LDA Joypad1_Pressed
    AND #$08
    BEQ CheckSelect
    LDA #15
    STA InputCooldown
    LDA #6
    STA ActionReq
    JMP EndNMI

CheckSelect:
    LDA Joypad1_Pressed
    AND #$20
    BEQ EndNMI
    LDA #15
    STA InputCooldown
    LDA #7
    STA ActionReq

EndNMI:
    PLA
    TAY
    PLA
    TAX
    PLA
    RTI

IrqProcess:
    PHA
    TXA
    PHA
    TYA
    PHA

    LDA $4015 
    LDA PlayState
    CMP #$01
    BEQ ProcessAudio 
    JMP IrqEnd

ProcessAudio:
    INC PlayDmcAddr
    LDA PlayDmcAddr
    CMP #$02
    BCC +
    
    LDA #$00
    STA PlayDmcAddr
    INC CurrentInnerBank
    
    INC BanksPlayedL
    BNE ++
    INC BanksPlayedH
++  
    LDA BanksPlayedL
    CMP TotalBanksL
    BNE CheckInner
    LDA BanksPlayedH
    CMP TotalBanksH
    BNE CheckInner
    
    LDA #$01
    STA RequestNextSong
    JMP IrqEnd

CheckInner:
    LDA CurrentInnerBank
    CMP #63
    BNE +
    INC CurrentOuterBank
    LDA #$00
    STA CurrentInnerBank
    
    LDX CurrentOuterBank
    LDA Table6000, X
    LDY Table6001, X
    JSR $0300
+   
    JSR TriggerDPCM

IrqEnd:
    PLA
    TAY
    PLA
    TAX
    PLA
    RTI

ClearScreen:
    LDA $2002
    LDA #$20
    STA $2006
    LDA #$00
    STA $2006
    LDX #$00
    LDY #$00
ClearScreenLoop:
    LDA #$00
    STA $2007
    INY
    BNE ClearScreenLoop
    INX
    CPX #$04
    BNE ClearScreenLoop
    RTS

; =========================================================
; ★ 8位真随机数发生器 (Galois LFSR) 与 Fisher-Yates 洗牌引擎
; =========================================================
get_random:
    LDA RANDOM_SEED
    BNE @do_lfsr
    LDA NmiCounter         ; 种子耗尽兜底
    BNE @set_seed
    LDA #$A5
@set_seed:
    STA RANDOM_SEED
@do_lfsr:
    LSR A           ; Galois LFSR 移位法
    BCC @no_eor
    EOR #$B4        ; 多项式 $B4，数学保证 255 次无重复满周期！
@no_eor:
    STA RANDOM_SEED
    RTS

generate_shuffle_list:
    LDX #0
@init_loop:         ; 1. 初始化顺序序列
    TXA
    STA $0600, X
    INX
    CPX #MAX_SONGS
    BNE @init_loop
    
    LDA #MAX_SONGS
    CMP #2
    BCC @done       ; 防呆：如果只有1首或0首歌，跳出防卡死

    LDX #MAX_SONGS
    DEX             ; 此时 X 就是 MAX_SONGS - 1
@shuffle_loop:
@roll:
    JSR get_random
    AND mask_table, X   ; 动态查表生成完美掩码
    STA TileTemp0       ; 借用 TileTemp0 作为随机缓存
    TXA
    CMP TileTemp0             
    BCC @roll           ; 如果上限 < 抽出的数，越界重抽
    
    LDY TileTemp0             
    LDA $0600, X        ; 内存交换
    PHA
    LDA $0600, Y
    STA $0600, X
    PLA
    STA $0600, Y
    
    DEX
    BNE @shuffle_loop
@done:
    LDA #0
    STA SHUFFLE_INDEX   ; 洗牌完成，归零洗牌指针
    RTS

; 动态区间掩码速查表
mask_table:
    .byte $00, $01, $03, $03, $07, $07, $07, $07
    .byte $0F, $0F, $0F, $0F, $0F, $0F, $0F, $0F
    .dsb 16, $1F
    .dsb 32, $3F
    .dsb 64, $7F
	
digit_tiles:
    .byte $02, $04, $06, $08, $0A, $0C, $0E, $10, $12, $14

stat_tile_data:
    .byte $6E,$6F, $72,$73, $00,$00, $00,$00
    .byte $70,$71, $74,$75, $00,$00, $00,$00
    .byte $66,$67, $6A,$6B, $00,$00, $00,$00
    .byte $68,$69, $6C,$6D, $00,$00, $00,$00
    .byte $AA,$AB, $76,$77, $00,$00, $00,$00
    .byte $AC,$AD, $78,$79, $00,$00, $00,$00
    .byte $76,$77, $7A,$7B, $00,$00, $00,$00
    .byte $78,$79, $7C,$7D, $00,$00, $00,$00

mode_tile_data:
    .byte $82,$83, $86,$87, $66,$67, $6A,$6B
    .byte $84,$85, $88,$89, $68,$69, $6C,$6D 
    .byte $8A,$8B, $8E,$8F, $66,$67, $6A,$6B
    .byte $8C,$8D, $90,$91, $68,$69, $6C,$6D 
    .byte $7E,$7F, $4E,$4F, $66,$67, $6A,$6B
    .byte $80,$81, $50,$51, $68,$69, $6C,$6D 
    .byte $7E,$7F, $4E,$4F, $8A,$8B, $8E,$8F
    .byte $80,$81, $50,$51, $8C,$8D, $90,$91 
	.byte $A6,$A7, $72,$73, $66,$67, $6A,$6B
    .byte $A8,$A9, $74,$75, $68,$69, $6C,$6D

DrawStatusUI:
    LDA PlayState
    ASL A
    ASL A
    ASL A
    ASL A
    TAX
    
    LDA #$21
    STA $2006
    LDA #$E9        
    STA $2006
    LDY #8
-   LDA stat_tile_data, X
    STA $2007
    INX
    DEY
    BNE -
    
    LDA #$22
    STA $2006
    LDA #$09        
    STA $2006
    LDY #8
-   LDA stat_tile_data, X
    STA $2007
    INX
    DEY
    BNE -
    RTS

DrawModeUI:
    LDA PlayMode
    ASL A
    ASL A
    ASL A
    ASL A
    TAX 
    
    LDA #$22
    STA $2006
    LDA #$29        
    STA $2006
    LDY #8
-   LDA mode_tile_data, X
    STA $2007
    INX
    DEY
    BNE -
    
    LDA #$22
    STA $2006
    LDA #$49        
    STA $2006
    LDY #8
-   LDA mode_tile_data, X
    STA $2007
    INX
    DEY
    BNE -
    RTS

DrawTrackUI:
    LDA CurrentSong
    CLC
    ADC #$01
    LDX #0
@tens1:
    CMP #10
    BCC @tens1_done
    SBC #10
    INX
    JMP @tens1
@tens1_done:
    LDY digit_tiles, X
    STY TileTemp0
    INY
    STY TileTemp1
    TAX
    LDY digit_tiles, X
    STY TileTemp2
    INY
    STY TileTemp3

    LDA #MAX_SONGS
    LDX #0
@tens2:
    CMP #10
    BCC @tens2_done
    SBC #10
    INX
    JMP @tens2
@tens2_done:
    LDY digit_tiles, X
    STY TileTemp4
    INY
    STY TileTemp5
    TAX
    LDY digit_tiles, X
    STY TileTemp6
    INY
    STY TileTemp7
    
    LDA #$21
    STA $2006
    LDA #$A9
    STA $2006
    LDA TileTemp0
    STA $2007
    LDA TileTemp2
    STA $2007
    LDA #$00            
    STA $2007
    LDA #$18            
    STA $2007
    LDA #$00            
    STA $2007
    LDA TileTemp4
    STA $2007
    LDA TileTemp6
    STA $2007

    LDA #$21
    STA $2006
    LDA #$C9
    STA $2006
    LDA TileTemp1
    STA $2007
    LDA TileTemp3
    STA $2007
    LDA #$00            
    STA $2007
    LDA #$19            
    STA $2007
    LDA #$00            
    STA $2007
    LDA TileTemp5
    STA $2007
    LDA TileTemp7
    STA $2007

    RTS

DrawTimeUI:
    ; ========== 绘制左侧：当前播放时间 ==========
    LDA TimerMinutes
    LDX #0
@tm_tens:
    CMP #10
    BCC @tm_tens_done
    SBC #10
    INX
    JMP @tm_tens
@tm_tens_done:
    LDY digit_tiles, X
    STY TileTemp0
    INY
    STY TileTemp1
    TAX
    LDY digit_tiles, X
    STY TileTemp2
    INY
    STY TileTemp3

    LDA TimerSeconds
    LDX #0
@ts_tens:
    CMP #10
    BCC @ts_tens_done
    SBC #10
    INX
    JMP @ts_tens
@ts_tens_done:
    LDY digit_tiles, X
    STY TileTemp4
    INY
    STY TileTemp5
    TAX
    LDY digit_tiles, X
    STY TileTemp6
    INY
    STY TileTemp7

    ; 写入当前时间上半部分
    LDA #$21
    STA $2006
    LDA #$69
    STA $2006
    LDA TileTemp0
    STA $2007
    LDA TileTemp2
    STA $2007
    LDA #$16
    STA $2007
    LDA TileTemp4
    STA $2007
    LDA TileTemp6
    STA $2007

    ; 写入当前时间下半部分
    LDA #$21
    STA $2006
    LDA #$89
    STA $2006
    LDA TileTemp1
    STA $2007
    LDA TileTemp3
    STA $2007
    LDA #$17
    STA $2007
    LDA TileTemp5
    STA $2007
    LDA TileTemp7
    STA $2007

    ; ========== ★ 修复 3：绘制右侧：歌曲总时长 ==========
    LDA TotalMinutes
    LDX #0
@tot_m_tens:
    CMP #10
    BCC @tot_m_tens_done
    SBC #10
    INX
    JMP @tot_m_tens
@tot_m_tens_done:
    LDY digit_tiles, X
    STY TileTemp0
    INY
    STY TileTemp1
    TAX
    LDY digit_tiles, X
    STY TileTemp2
    INY
    STY TileTemp3

    LDA TotalSeconds
    LDX #0
@tot_s_tens:
    CMP #10
    BCC @tot_s_tens_done
    SBC #10
    INX
    JMP @tot_s_tens
@tot_s_tens_done:
    LDY digit_tiles, X
    STY TileTemp4
    INY
    STY TileTemp5
    TAX
    LDY digit_tiles, X
    STY TileTemp6
    INY
    STY TileTemp7

    ; 写入总时长上半部分 ($2169 + 8 = $2171)
    LDA #$21
    STA $2006
    LDA #$71
    STA $2006
    LDA TileTemp0
    STA $2007
    LDA TileTemp2
    STA $2007
    LDA #$16
    STA $2007
    LDA TileTemp4
    STA $2007
    LDA TileTemp6
    STA $2007

    ; 写入总时长下半部分 ($2189 + 8 = $2191)
    LDA #$21
    STA $2006
    LDA #$91
    STA $2006
    LDA TileTemp1
    STA $2007
    LDA TileTemp3
    STA $2007
    LDA #$17
    STA $2007
    LDA TileTemp5
    STA $2007
    LDA TileTemp7
    STA $2007
    RTS

DrawStaticUI:
    LDA $2002
    LDA #$20
    STA $2006
    LDA #$00
    STA $2006
    LDA #<main_nametable_data
    STA $00
    LDA #>main_nametable_data
    STA $01
    LDX #$04
    LDY #$00
-   LDA ($00), Y
    STA $2007
    INY
    BNE -
    INC $01
    DEX
    BNE -
    RTS

Table6000:
    .byte $00, $04, $00, $04, $00, $04, $00, $04
    .byte $00, $04, $00, $04, $00, $04, $00, $04
    .byte $10, $14, $10, $14, $10, $14, $10, $14
    .byte $10, $14, $10, $14, $10, $14, $10, $14
    .byte $20, $24, $20, $24, $20, $24, $20, $24
    .byte $20, $24, $20, $24, $20, $24, $20, $24
    .byte $30, $34, $30, $34, $30, $34, $30, $34
    .byte $30, $34, $30, $34, $30, $34, $30, $34

Table6001:
    .byte $00, $00, $10, $10, $04, $04, $14, $14
    .byte $08, $08, $18, $18, $0C, $0C, $1C, $1C
    .byte $00, $00, $10, $10, $04, $04, $14, $14
    .byte $08, $08, $18, $18, $0C, $0C, $1C, $1C
    .byte $00, $00, $10, $10, $04, $04, $14, $14
    .byte $08, $08, $18, $18, $0C, $0C, $1C, $1C
    .byte $00, $00, $10, $10, $04, $04, $14, $14
    .byte $08, $08, $18, $18, $0C, $0C, $1C, $1C

PaletteData:
    .byte $11,$30,$30,$30, $11,$2A,$2A,$2A, $11,$28,$28,$28, $11,$30,$30,$30
    .byte $11,$30,$30,$30, $11,$2A,$2A,$2A, $11,$28,$28,$28, $11,$30,$30,$30

main_nametable_data:
    .dsb 96, $00 
    .byte $00,$00,$00,$00,$00,$00,  $2E,$06,$0E,$12, $00,  $38,$30,$32,$2E,  $00,  $92,$93, $96,$97, $66,$67, $6A,$6B, $9A,$9B,  $00,$00,$00,$00,$00,$00
    .byte $00,$00,$00,$00,$00,$00,  $2F,$07,$0F,$13, $00,  $39,$31,$33,$2F,  $00,  $94,$95, $98,$99, $68,$69, $6C,$6D, $9C,$9D,  $00,$00,$00,$00,$00,$00
    .byte $00, $37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37,$37, $00
    .dsb 32, $00
    .byte $00,$00,$00, $3A,$3B, $3E,$3F, $16, $00,  $AE,$AF,$B0,$B1,$B2,$B3,$B4,$B5,$B6,$B7,$B8,$B9,$BA,$BB,$BC,$BD,$BE,$BF,$C0,$C1,  $00,$00,$00
    .byte $00,$00,$00, $3C,$3D, $40,$41, $17, $00,  $C2,$C3,$C4,$C5,$C6,$C7,$C8,$C9,$CA,$CB,$CC,$CD,$CE,$CF,$D0,$D1,$D2,$D3,$D4,$D5,  $00,$00,$00
    .byte $00,$00,$00, $3A,$3B, $42,$43, $16, $00,  $D6,$D7,$D8,$D9,$DA,$DB,$DC,$DD,$DE,$DF,$E0,$E1,$E2,$E3,$E4,$E5,$E6,$E7,$E8,$E9,  $00,$00,$00
    .byte $00,$00,$00, $3C,$3D, $44,$45, $17, $00,  $EA,$EB,$EC,$ED,$EE,$EF,$F0,$F1,$F2,$F3,$F4,$F5,$F6,$F7,$F8,$F9,$FA,$FB,$FC,$FD,  $00,$00,$00
    .byte $00,$00,$00, $46,$47, $4A,$4B, $16, $00,  $02,$02,$16,$02,$02, $00, $18, $00, $02,$02,$16,$02,$02,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    .byte $00,$00,$00, $48,$49, $4C,$4D, $17, $00,  $03,$03,$17,$03,$03, $00, $19, $00, $03,$03,$17,$03,$03,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    .byte $00,$00,$00, $4E,$4F, $52,$53, $16, $00,  $02,$04, $00, $18, $00, $02,$04,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    .byte $00,$00,$00, $50,$51, $54,$55, $17, $00,  $03,$05, $00, $19, $00, $03,$05,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    .byte $00,$00,$00, $56,$57, $5A,$5B, $16, $00,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    .byte $00,$00,$00, $58,$59, $5C,$5D, $17, $00,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    .byte $00,$00,$00, $5E,$5F, $62,$63, $16, $00,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    .byte $00,$00,$00, $60,$61, $64,$65, $17, $00,  $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    .dsb 128, $00
    .byte $00,$00,$00,$00,$00,  $1A,$26,$1E, $66,$67, $6A,$6B, $18, $AA,$AB, $76,$77,  $00,$00,$00,  $1A,$28,$1E, $76,$77, $7A,$7B,  $00,$00,$00,$00,$00
    .byte $00,$00,$00,$00,$00,  $1B,$27,$1F, $68,$69, $6C,$6D, $19, $AC,$AD, $78,$79,  $00,$00,$00,  $1B,$29,$1F, $78,$79, $7C,$7D,  $00,$00,$00,$00,$00
    .byte $00,$00,$00,  $1A,$1C,$1E, $A2,$A3, $3A,$3B,  $00,$00,$00,  $1A,$20,$22,$24,$22,$32,$2A,$1E, $66,$67, $6A,$6B, $5E,$5F, $62,$63,  $00,$00,$00
    .byte $00,$00,$00,  $1B,$1D,$1F, $A4,$A5, $3C,$3D,  $00,$00,$00,  $1B,$21,$23,$25,$23,$33,$2B,$1F, $68,$69, $6C,$6D, $60,$61, $64,$65,  $00,$00,$00
    .dsb 96, $00
    ; ★ 修复 1: 补齐缺失的 64 字节属性表，确保全屏文字颜色统一纯正
    .dsb 64, $00

Table_Outer:
{TABLE_OUTER}
Table_Inner:
{TABLE_INNER}
Table_TotalL:
{TABLE_TOTALL}
Table_TotalH:
{TABLE_TOTALH}
Table_TimeM:
{TABLE_TIMEM}
Table_TimeS:
{TABLE_TIMES}

MainFontData:
    .incbin "main_font.chr"

    .pad $FFFA, $FF
NMI:
    .word NmiProcess
RESET:
    .word ResetProcess
IRQ:
    .word IrqProcess