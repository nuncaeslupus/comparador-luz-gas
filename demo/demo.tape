# The README demo: `make demo` renders this to demo/demo.gif.
# It answers from a recorded CNMC snapshot (demo/offline.py), so it runs offline.
Output demo/demo.gif
Require python
Set Shell bash
Set FontSize 15
Set Width 1240
Set Height 700
Set Padding 20
Set Theme "Catppuccin Mocha"
Set TypingSpeed 45ms

Hide
Type "cd demo && export PS1='$ ' && alias comparador-luz-gas='python offline.py' && clear"
Enter
Show

Type "# Three facts in (postcode, kWh/year), offers out. Recorded CNMC snapshot:"
Enter
Type "comparador-luz-gas --cp 28001 --consumo 2500 --texto --top 5 2>/dev/null | head -n 9"
Sleep 400ms
Enter
Sleep 7s

Type "clear; # The same query as JSON, ready for an LLM:"
Enter
Type "comparador-luz-gas --cp 28001 --consumo 2500 --top 1 2>/dev/null | head -n 14"
Sleep 400ms
Enter
Sleep 5s
