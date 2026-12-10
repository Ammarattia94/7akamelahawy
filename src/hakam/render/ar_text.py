"""Arabic-capable text rendering without libraqm.
Shapes with HarfBuzz (uses the font's GSUB, so Cairo/Rakkas render with proper
joining + lam-alef ligatures) and rasterizes glyphs with FreeType, returning a
tightly-cropped RGBA image. Pure-Arabic text -> RTL; digit labels -> LTR.
"""
import re
import uharfbuzz as hb
import freetype
from PIL import Image, ImageChops

_BLOB={}
def _blob(path):
    if path not in _BLOB:
        with open(path,"rb") as f: _BLOB[path]=f.read()
    return _BLOB[path]

def render(path, text, px, wght=None, color=(255,255,255), rtl=True):
    """Return (RGBA image tightly cropped to the inked text, width, height)."""
    px=int(px)
    if rtl:
        # HarfBuzz lays the whole buffer right-to-left (no bidi), so pre-flip number runs
        # inside Arabic text to keep "١٢٠" reading as one hundred and twenty.
        text=re.sub(r"[0-9\u0660-\u0669][0-9\u0660-\u0669.,]*", lambda m: m.group(0)[::-1], text)
    face=hb.Face(_blob(path)); font=hb.Font(face); upem=face.upem
    font.scale=(upem,upem)
    if wght is not None:
        try: font.set_variations({"wght":float(wght)})
        except Exception: pass
    buf=hb.Buffer(); buf.add_str(text); buf.guess_segment_properties()
    buf.direction="rtl" if rtl else "ltr"
    hb.shape(font,buf)
    infos=buf.glyph_infos; poss=buf.glyph_positions
    sc=px/upem

    ft=freetype.Face(path); ft.set_char_size(px*64)
    if wght is not None:
        try: ft.set_var_design_coords([float(wght)])
        except Exception: pass

    pen=0.0; placed=[]
    for info,pos in zip(infos,poss):
        gid=info.codepoint
        xoff=pos.x_offset*sc; yoff=pos.y_offset*sc; ax=pos.x_advance*sc
        ft.load_glyph(gid, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_NORMAL)
        bmp=ft.glyph.bitmap; left=ft.glyph.bitmap_left; top=ft.glyph.bitmap_top
        if bmp.width>0 and bmp.rows>0:
            gimg=Image.frombytes("L",(bmp.width,bmp.rows),bytes(bmp.buffer))
            placed.append((pen+xoff+left, top+yoff, gimg))
        pen+=ax

    pad=int(px*0.5)
    Wc=int(pen)+2*pad; Hc=int(px*2.2); base=int(px*1.5)
    canvas=Image.new("L",(max(Wc,1),Hc),0)
    for gx,top,gimg in placed:
        x=int(round(gx))+pad; y=int(round(base-top))
        region=canvas.crop((x,y,x+gimg.width,y+gimg.height))
        canvas.paste(ImageChops.lighter(region,gimg),(x,y))
    bbox=canvas.getbbox()
    if bbox is None:
        return Image.new("RGBA",(1,1),(0,0,0,0)),1,1
    canvas=canvas.crop(bbox)
    rgba=Image.new("RGBA",canvas.size,color+(0,)); rgba.putalpha(canvas)
    return rgba,canvas.width,canvas.height

def blit(base,xy,path,text,px,wght=700,color=(255,255,255),rtl=True,
         anchor="mm",shadow=(34,26,15),soff=5):
    """Composite shaped text onto `base` (RGBA) with an optional drop shadow."""
    img,w,h=render(path,text,px,wght,color,rtl)
    ax,ay=xy
    if "m" in anchor[0:1] or anchor in ("mm","mt","mb"): x=int(ax-w/2)
    else: x=int(ax-w/2)
    # horizontal: anchor letter1 -> l/m/r ; vertical: letter2 -> t/m/b
    ha=anchor[0]; va=anchor[1] if len(anchor)>1 else "m"
    x = int(ax) if ha=="l" else int(ax-w) if ha=="r" else int(ax-w/2)
    y = int(ay) if va=="t" else int(ay-h) if va=="b" else int(ay-h/2)
    if shadow is not None:
        sh,sw,shh=render(path,text,px,wght,shadow,rtl)
        base.alpha_composite(sh,(x+soff,y+soff))
    base.alpha_composite(img,(x,y))
    return w,h

def width(path,text,px,wght=700,rtl=True):
    _,w,_=render(path,text,px,wght,(0,0,0),rtl); return w
