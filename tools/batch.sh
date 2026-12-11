#!/bin/bash
# usage: batch.sh START COUNT MAXSECS
cd /home/claude/ftt/gen
end=$(( $(date +%s) + $3 ))
for ((s=$1; s<$1+$2; s++)); do
  [ -f /home/claude/ftt/hands/h$s.json ] && continue
  [ $(date +%s) -gt $end ] && break
  PYTHONPATH=. timeout 900 python3 gen.py $s /home/claude/ftt/hands/h$s.json >> /home/claude/ftt/hands/log.txt 2>&1 || echo "FAIL $s" >> /home/claude/ftt/hands/log.txt
done
echo DONE >> /home/claude/ftt/hands/log.txt
