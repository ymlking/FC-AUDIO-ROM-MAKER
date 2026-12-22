; === 动态参数区 (会被 Python 脚本自动修改) ===
DPCM_RATE = $0F
TOTAL_BANKS = $06
; ============================================

; --- iNES 1.0 Header ---
 .byte "NES", $1A
 .byte 64        ; 64 * 16KB = 1024KB PRG (1MB)
 .byte 1         ; 1 * 8KB = 8KB CHR
 .byte $50       ; Mapper 5, 水平镜像
 .byte $00       ; iNES 1.0 标志
 .byte $00, $00, $00, $00, $00, $00, $00, $00

; ==========================================================
; PRG ROM 音频数据区 (前 127 个 8KB Bank，共 1016 KB)
; ==========================================================
 .incbin "temp_prg_audio.bin"

; ==========================================================
; PRG ROM 程序代码区 (最后 1 个 8KB Bank，硬连线至 $E000-$FFFF)
; ==========================================================
 .base $E000

CurrentBank = $80
PlayDmcAddr = $81      

TimerMinutes = $10
TimerSeconds = $11
TimerFrames  = $12
TimerUpdate  = $13
MinTens      = $14    ; 缓存分钟十位
MinUnits     = $15    ; 缓存分钟个位
SecTens      = $16    ; 缓存秒钟十位
SecUnits     = $17    ; 缓存秒钟个位

ResetProcess:                   
 SEI
 CLD
 LDX #$FF
 TXS
 LDA #$00
 STA $2000
 STA $2001
 
 STA $4010
 LDA #$40
 STA $4017
 LDA #$00 
 STA $4015
 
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
 
PaletteClear:                   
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
 ; 移除了原有的 JSR ClearScreen，直接依赖下方的 DrawScreenFromBin 进行整屏覆盖
 
PortInit:                       
 LDA #$00
 STA $5105      
 LDA #$03
 STA $5100      
 LDA #$FF
 STA $5117      
 
 LDA #$01
 STA $5101      
 LDA #$00
 STA $5130      
 STA $5127      
 STA $512B      
 
 JSR DrawScreenFromBin  ; ★ 直接从 ROM 推送 1024 字节 UI 到显存

PrgInit:
 LDA #$00
 STA CurrentBank
 STA PlayDmcAddr

 ORA #$80       
 STA $5116

 LDA #$00       
 STA $4012
 LDA #$FF       
 STA $4013
 
 LDA #DPCM_RATE
 ORA #$80
 STA $4010
 
 LDA #$40
 STA $4011      

 LDA #$0F
 STA $4015      
 LDA #$1F       
 STA $4015
 
 CLI            

MainLoop:
 JMP MainLoop
 
; ★ 极速屏幕加载逻辑
DrawScreenFromBin:
 LDA $2002
 LDA #$20
 STA $2006
 LDA #$00
 STA $2006
 
 LDA #<temp_screen
 STA $00
 LDA #>temp_screen
 STA $01
 LDX #$04        ; 4页 = 1024字节
 LDY #$00
DrawScreenLoop:
 LDA ($00), Y
 STA $2007
 INY
 BNE DrawScreenLoop
 INC $01
 DEX
 BNE DrawScreenLoop

WaitVblank3:
 BIT $2002
 BPL WaitVblank3       
 LDA #$00
 STA $2005             
 STA $2005             
 LDA #$0E              
 STA $2001
 LDA #$90              
 STA $2000
 RTS

PaletteData:
 .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30
 .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30

; ★ 硬核双行刷新逻辑
UpdateScreenTime:
 ; ---------------------------------
 ; 更新上半部分字模 (Y=22, X=10 -> $22CA)
 ; ---------------------------------
 LDA $2002
 LDA #$22
 STA $2006
 LDA #$CA       
 STA $2006

 LDA MinTens
 JSR GetTopTile
 STA $2007
 LDA MinUnits
 JSR GetTopTile
 STA $2007

 ; ---------------------------------
 ; 跳过静态的 ":" 冒号，向右偏移 3 个 Tile
 ; ---------------------------------
 LDA $2002
 LDA #$22
 STA $2006
 LDA #$CD       
 STA $2006

 LDA SecTens
 JSR GetTopTile
 STA $2007
 LDA SecUnits
 JSR GetTopTile
 STA $2007

 ; ---------------------------------
 ; 更新下半部分字模 (Y=23, X=10 -> $22EA)
 ; ---------------------------------
 LDA $2002
 LDA #$22
 STA $2006
 LDA #$EA       
 STA $2006

 LDA MinTens
 JSR GetBotTile
 STA $2007
 LDA MinUnits
 JSR GetBotTile
 STA $2007

 ; ---------------------------------
 ; 下半部跳过静态 ":" 冒号
 ; ---------------------------------
 LDA $2002
 LDA #$22
 STA $2006
 LDA #$ED       
 STA $2006

 LDA SecTens
 JSR GetBotTile
 STA $2007
 LDA SecUnits
 JSR GetBotTile
 STA $2007

 LDA #$00
 STA $2005
 STA $2005
 RTS

; ★ Python强绑定的极速推算
GetTopTile:
 ASL A          
 CLC
 ADC #$01       
 RTS

GetBotTile:
 ASL A          
 CLC
 ADC #$02       
 RTS

; ★ 直接返回十六进制除以10的商和余数
HexToDec:
 LDX #$00       
HexLoop:
 CMP #10
 BCC HexDone
 SBC #10
 INX
 JMP HexLoop
HexDone:
 RTS

IrqProcess:
 PHA
 TXA
 PHA
 TYA
 PHA

 LDA $4015
 
 INC PlayDmcAddr
 LDA PlayDmcAddr
 CMP #$02       
 BCC SetupNextPlay
 
 LDA #$00
 STA PlayDmcAddr
 
 INC CurrentBank
 LDA CurrentBank
 CMP #TOTAL_BANKS       
 BCC SetupNextPlay
 
 LDA #$00
 STA CurrentBank
 STA PlayDmcAddr
 
 LDA #$00
 STA TimerFrames
 STA TimerSeconds
 STA TimerMinutes
 LDA #$01
 STA TimerUpdate

SetupNextPlay:
 LDA CurrentBank
 ORA #$80
 STA $5116

 LDA PlayDmcAddr
 BEQ IsChunk0
IsChunk1:
 LDA #$40        
 BNE SetAddr
IsChunk0:
 LDA #$00        
SetAddr:
 STA $4012
 
 LDA #$FF
 STA $4013

 LDA #DPCM_RATE
 ORA #$80        
 STA $4010

 LDA #$1F
 STA $4015

 PLA
 TAY
 PLA
 TAX
 PLA
 RTI

NmiProcess:
 PHA
 TXA
 PHA
 TYA
 PHA

 INC TimerFrames
 LDA TimerFrames
 CMP #60
 BNE CheckUpdatePPU
 LDA #0
 STA TimerFrames

 INC TimerSeconds
 LDA TimerSeconds
 CMP #60
 BNE SetUpdateFlag
 LDA #0
 STA TimerSeconds

 INC TimerMinutes

SetUpdateFlag:
 LDA #1
 STA TimerUpdate

CheckUpdatePPU:
 LDA TimerUpdate
 BEQ EndNMI

 ; 提前算好 CPU 数据
 LDA TimerMinutes
 JSR HexToDec
 STX MinTens
 STA MinUnits

 LDA TimerSeconds
 JSR HexToDec
 STX SecTens
 STA SecUnits

 JSR UpdateScreenTime
 LDA #0
 STA TimerUpdate

EndNMI:
 PLA
 TAY
 PLA
 TAX
 PLA
 RTI
 
; ==========================================================
; 全局屏幕映射包含区 (★ 修正：必须放在中断向量 $FFFA 之前！)
; ==========================================================
temp_screen:
 .incbin "temp_screen.bin"

; --- 中断向量表必须死死钉在 Bank 尾部 ---
 dsb $FFFA - $, $FF
NMI:
 .word NmiProcess
RESET:
 .word ResetProcess
IRQ:
 .word IrqProcess   

; ==========================================================
; CHR ROM 区域
; ==========================================================
 .base $0000
 .incbin "temp_font.chr"        
 dsb $2000 - $, $00