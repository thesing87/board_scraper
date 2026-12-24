"""게임 안에서 지금과 새것: in7.py <이름표> <길 번호> <차>. form/game이 있으면 그 파일로 바꿔 보냄(--new)"""
from g import *
tag, track, car = sys.argv[1], int(sys.argv[2]), sys.argv[3]
if '--new' in sys.argv:                                                   # 시험 서버가 app/static 대신 새 파일을 주게 함
    import builtins; real = builtins.open; root = os.path.normcase(os.path.abspath(ROOT + '/app/static'))
    def swap(p, *a, **k):
        if isinstance(p, (str, os.PathLike)):
            q = os.path.normcase(os.path.abspath(p))
            if q.startswith(root): n = HERE + '/form/game' + q[len(root):]; p = n if os.path.isfile(n) else p
        return real(p, *a, **k)
    builtins.open = swap; import io; io.open = swap
size(390, 844); rich(1234, 4, ['police', 'fire', 'gold', 'ice', 'blue', 'green', 'yellow'], car); open_game(); shot(f'i7_{tag}_0')
d.execute_async_script("const [i, done] = arguments; minicar.look(i).then(done)", track); js("minicar.race()"); wait("minicar.S.mode === 'play'"); wait("minicar.S.clock > minicar.S.start"); time.sleep(.5); shot(f'i7_{tag}_1')
print(js("return performance.getEntriesByType('resource').filter(e => /minicar\\/(m-)?red/.test(e.name)).map(e => [e.name.split('/').pop(), e.decodedBodySize])"), logs()); bye()
