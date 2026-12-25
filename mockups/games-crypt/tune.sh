# 세기를 바꿔 가며 실력 셋을 나란히 재기: bash tune.sh '{"hp":2.4}' '{"hp":2.8}'
N=${NODE:-node}; O=$(mktemp -d); i=0
for t in "$@"; do i=$((i+1)); for s in 0.1 0.5 0.95; do (T="$t" timeout 90 "$N" simtest.mjs ${D:-1} $s > $O/${i}_$s.txt 2>&1 &); done; done
for k in $(seq 1 45); do sleep 1.5; [ $(cat $O/*.txt 2>/dev/null | wc -l) -ge $((i*3)) ] && break; done
for f in $O/*; do echo "$(basename $f .txt) $(cut -d'|' -f1,2,5 $f)"; done
