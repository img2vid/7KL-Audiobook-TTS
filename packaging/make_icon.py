# SPDX-License-Identifier: GPL-3.0-only
"""Render the original 7KL book-and-wave logo into a multi-resolution Windows ICO.
No third-party graphics packages are needed. SVG companion is the canonical design.
"""
import pathlib, struct, zlib, math, sys
def png(size):
    n=size*3
    def pixel(x,y):
        # rounded navy square; open book; green vertical waveform strokes
        qx=max(44-x,0,x-212);qy=max(44-y,0,y-212)
        if qx*qx+qy*qy>44*44:return (0,0,0,0)
        c=(23,63,103,255)
        if 42<=x<=214:
            t=abs(x-128)/86
            top=79-25*t*(1-t)-8*t
            bottom=191-10*t-17*t*(1-t)
            if top<=y<=bottom:c=(241,247,255,255)
        if 124.5<=x<=131.5 and 80<=y<=190:c=(23,63,103,255)
        for a,lo,hi in [(69,106,144),(86,95,155),(103,111,139),(153,114,134),(170,92,156),(187,102,140)]:
            if (x-a)**2+(y-min(max(y,lo),hi))**2<=16:c=(40,131,111,255)
        return c
    rows=[]
    for j in range(size):
        row=bytearray([0])
        for i in range(size):
            samples=[pixel((i+(a+.5)/3)*256/size,(j+(b+.5)/3)*256/size) for a in range(3) for b in range(3)]
            row.extend(round(sum(c[k] for c in samples)/9) for k in range(4))
        rows.append(row)
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows),9))+chunk(b'IEND',b'')
def main():
    out=pathlib.Path(sys.argv[1]);out.parent.mkdir(parents=True,exist_ok=True)
    sizes=[16,24,32,48,64,128,256];images=[png(n) for n in sizes]
    offset=6+16*len(sizes);entries=[]
    for n,data in zip(sizes,images):
        entries.append(struct.pack('<BBBBHHII',n%256,n%256,0,0,1,32,len(data),offset));offset+=len(data)
    out.write_bytes(struct.pack('<HHH',0,1,len(sizes))+b''.join(entries)+b''.join(images))
if __name__=='__main__':main()
