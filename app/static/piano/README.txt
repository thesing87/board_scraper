노래 '음정 연습'에서 목표 음을 들려줄 때(karaoke-live.js의 playTone), 녹음한 노래를 들을 때 '기준음'으로(long/, karaoke.js의 syncTone) 쓰는 피아노 소리

원본: Salamander Grand Piano V3 (야마하 C5 그랜드 피아노 녹음)
만든 사람: Alexander Holm
사용 조건: Creative Commons Attribution 3.0 (CC BY 3.0) https://creativecommons.org/licenses/by/3.0/
  → 만든 사람 이름을 밝히면 자유롭게 쓸 수 있음. 음정 연습 화면 맨 아래에도 적어 둠 (karaoke.html의 pr-credit). 지우지 말 것
받은 곳: npm @audio-samples/piano-mp3-velocity8 1.0.5 (원본을 MP3로 바꾼 것, 세기 8)

바꾼 것: 단3도 간격 15개만 골라 앞 2.2초만 남기고, 한 채널·64kbps로 줄이고, 소리 크기를 비슷하게 맞춤
  long/: 앞 6초. 진짜 피아노는 1초면 20dB쯤 작아져 노래에 묻히므로, 치는 순간은 그대로 두고 뒤를 키워 천천히 작아지게 함 (1초 뒤 -6dB, 3초 뒤 -11dB). 48kbps
파일 이름은 음 번호(MIDI): 42=파#2 … 60=도4 … 84=도6. 사이 음은 가까운 파일의 재생 빠르기를 바꿔 냄 (반음 하나까지)
녹음마다 조율이 몇 센트씩 다른 것은 karaoke-live.js의 PIANO_CENTS로 바로잡음 (파일을 바꾸면 이 값도 다시 잴 것)
