# 로또 보조 조회 (집 PC용)
# GitHub 자동 조회가 막힌 주에만 실행: 집 인터넷으로 동행복권 결과를 받아 GitHub에 반영 요청
# 처음 한 번: 같은 폴더에 token.txt 파일을 만들고 GitHub 토큰(Actions 실행 권한)을 붙여 넣어 저장
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$repo = 'DAZZ9137/Lotto-Challenge'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$tokenFile = Join-Path $here 'token.txt'
if (-not (Test-Path $tokenFile)) { Write-Host "token.txt 가 없습니다. 같은 폴더에 GitHub 토큰을 저장해 주세요."; Read-Host '엔터를 누르면 닫힙니다'; exit 1 }
$token = (Get-Content $tokenFile -Raw).Trim()

# 1) 반영할 회차: 저장소의 current.json
$cur = Invoke-RestMethod "https://raw.githubusercontent.com/$repo/main/data/current.json?t=$([DateTime]::Now.Ticks)"
$drw = [int]$cur.drw
Write-Host "반영할 회차: $drw 회 ($($cur.date))"

# 2) 동행복권 조회 (집 인터넷)
$ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
$s = New-Object Microsoft.PowerShell.Commands.WebRequestSession
Invoke-WebRequest 'https://www.dhlottery.co.kr/lt645/result' -WebSession $s -UserAgent $ua -UseBasicParsing | Out-Null
$h = @{ 'X-Requested-With'='XMLHttpRequest'; 'AJAX'='true'; 'Referer'='https://www.dhlottery.co.kr/lt645/result'; 'Accept'='application/json' }
$r = Invoke-RestMethod "https://www.dhlottery.co.kr/lt645/selectPstLt645InfoNew.do?srchDir=center&srchLtEpsd=$drw" -WebSession $s -UserAgent $ua -Headers $h
$it = $r.data.list | Where-Object { [int]$_.ltEpsd -eq $drw } | Select-Object -First 1
if (-not $it) { Write-Host "$drw 회 결과가 아직 게시되지 않았습니다."; Read-Host '엔터를 누르면 닫힙니다'; exit 1 }
$nums = @($it.tm1WnNo,$it.tm2WnNo,$it.tm3WnNo,$it.tm4WnNo,$it.tm5WnNo,$it.tm6WnNo) | ForEach-Object {[int]$_} | Sort-Object
$ymd = [string]$it.ltRflYmd; $date = "$($ymd.Substring(0,4)).$($ymd.Substring(4,2)).$($ymd.Substring(6,2))"
$manual = "$drw $date $($nums -join ' ') $([int]$it.bnsWnNo)"
Write-Host "조회 결과: $manual"

# 3) GitHub에 반영 요청 (주간 결과 반영 워크플로를 직접 입력값으로 실행)
$body = @{ ref='main'; inputs=@{ manual=$manual } } | ConvertTo-Json
Invoke-RestMethod -Method Post "https://api.github.com/repos/$repo/actions/workflows/weekly.yml/dispatches" `
  -Headers @{ Authorization="Bearer $token"; Accept='application/vnd.github+json' } -Body $body -ContentType 'application/json'
Write-Host "반영 요청 완료. 2~3분 뒤 웹앱을 새로 고침하세요."
Read-Host '엔터를 누르면 닫힙니다'
