from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from math import hypot,sin,cos,pi
from pathlib import Path
import sys
import base64
# Original vector strokes. Each numeral is separately drawn with chamfered
# corners, rounded stroke joins and a small forward slope.
P={
"0":[[(180,650),(405,650),(475,580),(475,130),(405,60),(180,60),(110,130),(110,580),(180,650)]],
"1":[[(165,550),(294,650),(294,60)],[(135,60),(455,60)]],
"2":[[(114,550),(180,650),(410,650),(475,584),(475,480),(114,128),(114,60),(475,60)]],
"3":[[(118,590),(180,650),(400,650),(475,575),(475,438),(405,356),(475,274),(475,133),(400,60),(180,60),(114,126)],[(274,356),(405,356)]],
"4":[[(400,650),(110,245),(475,245)],[(400,650),(400,60)]],
"5":[[(475,650),(120,650),(120,365),(395,365),(475,285),(475,132),(405,60),(180,60),(112,127)]],
"6":[[(470,590),(402,650),(180,650),(112,580),(112,134),(180,60),(405,60),(475,132),(475,276),(405,350),(112,350)]],
"7":[[(110,650),(475,650),(475,584),(210,60)]],
"8":[[(180,650),(405,650),(475,580),(475,437),(405,356),(475,278),(475,130),(405,60),(180,60),(110,130),(110,278),(180,356),(110,437),(110,580),(180,650)],[(180,356),(405,356)]],
"9":[[(475,356),(180,356),(110,428),(110,580),(180,650),(405,650),(475,580),(475,134),(405,60),(178,60),(112,128)]],
".":[[(104,66),(114,66)]],
}
def point(x,y):return (round(x+.15*(y-300)),round(y))
def contour(pen,pts):
 # Consistent winding for overlapping strokes; nonzero fill in TrueType.
 area=sum(pts[i][0]*pts[(i+1)%len(pts)][1]-pts[(i+1)%len(pts)][0]*pts[i][1] for i in range(len(pts)))
 if area>0:pts=list(reversed(pts))
 pen.moveTo(point(*pts[0]))
 for p in pts[1:]:pen.lineTo(point(*p))
 pen.closePath()
def glyph(paths,r=73):
 pen=TTGlyphPen(None)
 for pts in paths:
  for x,y in pts:
   contour(pen,[(x+r*cos(i*2*pi/12),y+r*sin(i*2*pi/12)) for i in range(12)])
  for (x,y),(X,Y) in zip(pts,pts[1:]):
   L=hypot(X-x,Y-y)
   if not L:continue
   nx,ny=-(Y-y)*r/L,(X-x)*r/L
   contour(pen,[(x+nx,y+ny),(X+nx,Y+ny),(X-nx,Y-ny),(x-nx,y-ny)])
 return pen.glyph()
order=[".notdef","space"]+["digit"+str(i) for i in range(10)]+["period"]
g={".notdef":TTGlyphPen(None).glyph(),"space":TTGlyphPen(None).glyph()}
for ch,paths in P.items():g["period" if ch=="." else "digit"+ch]=glyph(paths,43 if ch=="." else 73)
fb=FontBuilder(1000,isTTF=True);fb.setupGlyphOrder(order);fb.setupCharacterMap({32:"space",46:"period",**{ord(str(i)):"digit"+str(i) for i in range(10)}})
fb.setupGlyf(g)
# tabular digits; narrow period
fb.setupHorizontalMetrics({k:(300 if k in ["space","period"] else 660,0 if k in ["space",".notdef"] else g[k].xMin) for k in order})
fb.setupHorizontalHeader(ascent=800,descent=-150)
fb.setupNameTable({"familyName":"Kawasaki Alpine Digits","styleName":"Heavy Italic","uniqueFontIdentifier":"KawasakiAlpineDigits-v2","fullName":"Kawasaki Alpine Digits Heavy Italic","psName":"KawasakiAlpineDigits-HeavyItalic","version":"Version 2.0"})
fb.setupOS2(sTypoAscender=800,sTypoDescender=-150,usWinAscent=800,usWinDescent=150);fb.setupPost();fb.setupMaxp()
fb.font.flavor="woff"
out=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/"ski-assets"/"kawasaki-alpine-digits.woff"
out.parent.mkdir(parents=True,exist_ok=True)
fb.save(out)
print(out, out.stat().st_size)
