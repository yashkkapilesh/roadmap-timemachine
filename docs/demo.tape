# Record a terminal demo GIF with vhs (https://github.com/charmbracelet/vhs):
#   pip install -e . && vhs docs/demo.tape
Output docs/demo.gif
Set FontSize 16
Set Width 1200
Set Height 760
Set Theme "GitHub Dark"
Set TypingSpeed 40ms

Type "roadmap-timemachine --demo | head -30"
Enter
Sleep 4s
Type "roadmap-timemachine report examples/snapshots --max-thrash 20 -q; echo exit=$?"
Enter
Sleep 3s
Type "roadmap-timemachine report examples/snapshots --out-dir site -q && ls site site/at | head"
Enter
Sleep 3s
