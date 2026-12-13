"""Exercise detection on synthetic pixels. No game or personal captures required."""
import unittest
from pathlib import Path
import os
import tempfile
from unittest.mock import patch
from locator import cv2, np, score, locate_views
from vision import analyze, DIGITS
import runner


def sample_frame(value=100749, gold=False):
    """Draw only the geometric cues needed by the detector, in BGR order."""
    frame = np.full((1242, 661, 3), (235, 225, 208), dtype=np.uint8)
    frame[:66] = 255
    for i, char in enumerate(str(value)):
        rows = next(bits for bits, ch in DIGITS.items() if ch == char)
        width = 2 if char == "1" else 4
        for row, bits in enumerate(rows):
            for col in range(width):
                if bits & (1 << (width - 1 - col)):
                    x, y = 76 + 49*i + col*10, 191 + row*10
                    frame[y:y+10, x:x+10] = 66

    color = (103, 177, 205) if gold else (93, 50, 51)
    cv2.circle(frame, (206, 648), 18, color, -1)
    frame[672:751, 188:225] = color
    cv2.ellipse(frame, (484, 586), (65, 38), 0, 0, 360, (85, 125, 160), -1)
    for radius, bgr in [(29, (250, 153, 106)), (23, (255, 255, 255)),
                        (17, (97, 103, 242)), (9, (90, 57, 60))]:
        cv2.circle(frame, (331, 1175), radius, bgr, -1)
    return frame


class WindowRecognition(unittest.TestCase):
    def setUp(self):
        self.f=sample_frame()
        self.dist=analyze(self.f).distance

    def test_full(self):
        [(view,points)]=locate_views(self.f)
        self.assertEqual((view.x,view.y,view.width,view.height,points),(0,66,661,1176,100749))
        self.assertEqual(view.point(.29,.77),(192,956))

    def test_transforms(self):
        for w,h in ((220,392),(320,569),(360,640),(480,854),(970,1725),(418,625),(438,908),(670,805)):
            with self.subTest(size=(w,h)):
                canvas=cv2.resize(self.f[66:],(w,h),interpolation=cv2.INTER_AREA)
                picture=cv2.copyMakeBorder(canvas,90,45,125,316,cv2.BORDER_CONSTANT,value=(22,20,20))
                [(view,value)]=locate_views(picture)
                self.assertEqual(value,100749)
                self.assertLess(abs(view.x-125),3)
                self.assertLess(abs(view.y-90),4)
                self.assertLess(abs(analyze(view.frame(picture)).distance-self.dist),3)
                x,y=view.point(.29,.77)
                self.assertTrue(125<x<125+w and 90<y<90+h)

    def test_two(self):
        a=cv2.resize(self.f[66:],(360,640))
        b=cv2.resize(sample_frame(0, gold=True)[66:],(360,640))
        raw=np.zeros((785,1100,3),np.uint8)
        raw[55:695,60:420]=a
        raw[77:717,589:949]=b
        items=locate_views(raw)
        self.assertEqual(sorted([pts for _,pts in items]),[0,100749])

    def test_score(self):
        for n in (0, 1, 207, 53648, 90127, 100025, 1234567):
            self.assertEqual(score(sample_frame(n)), n)

    def test_duration(self):
        times=[runner.duration(d) for d in range(33,460)]
        self.assertTrue(all(a < b for a,b in zip(times,times[1:])))
        self.assertLess(max(times),1200)

    def test_non_game(self):
        for val in (0,130,255):
            self.assertFalse(locate_views(np.full((768,1366,3),val,dtype=np.uint8)))
        self.f[455:830]=230
        self.assertFalse(locate_views(self.f))

    def test_read_only(self):
        with tempfile.TemporaryDirectory() as folder:
            blocked=Path(folder)/'fake.exe'
            blocked.touch()
            with patch.object(runner,'BASE',blocked),patch.dict(os.environ,LOCALAPPDATA=folder):
                self.assertEqual(runner.log_root(),Path(folder)/'跳一跳助手'/'logs')

if __name__=='__main__':
    unittest.main()
