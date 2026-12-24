"""차고(차 고르기)와 첫 화면 찍기"""
from g import *
size(390, 844); rich(5000, 4, ['police', 'ice', 'fire', 'blue', 'yellow', 'green'], 'ice'); open_game(); shot('gar0')
b = js("""const b = [...document.querySelectorAll('button')].find(b => b.offsetParent && /차고|차 고르기/.test(b.textContent)); if (b) b.click(); return b && b.textContent"""); time.sleep(1.6); shot('gar1'); js("minicar.race()"); wait("minicar.S.mode === 'play'"); time.sleep(4); shot('gar2'); print(b, logs()); montage('see_gar.jpg', 760, ['gar0', 'gar1', 'gar2']); bye()
