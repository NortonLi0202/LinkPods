"""Host contract for the compact, one-index OBJ reader and the shipped GLES assets."""
import math
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / 'apps/android'
RAW = APP / 'res/raw'


class PodModelsTest(unittest.TestCase):
    def test_geometry_and_materials(self):
        total = 0
        for name, extra in [('earbuds', 'silicone_tip'), ('case', 'led_dot')]:
            path = RAW / (name + '.obj')
            self.assertLess(path.stat().st_size, 1_500_000)
            points, normals, materials = [], [], set()
            faces = 0
            for line in path.read_text('ascii').splitlines():
                tag, *fields = line.split()
                if tag == 'v':
                    points.append(tuple(map(float, fields)))
                elif tag == 'vn':
                    n = tuple(map(float, fields))
                    self.assertAlmostEqual(math.hypot(*n), 1, places=5)
                    normals.append(n)
                elif tag == 'usemtl':
                    materials.add(fields[0])
                elif tag == 'f':
                    self.assertEqual(len(fields), 3)
                    indices = []
                    for corner in fields:
                        i, j = corner.split('//')
                        self.assertEqual(i, j)
                        self.assertTrue(1 <= int(i) <= len(points))
                        indices.append(int(i)-1)
                    a, b, c = (points[i] for i in indices)
                    x, y, z = (u-v for u, v in zip(b, a))
                    r, s, t = (u-v for u, v in zip(c, a))
                    face = (y*t-z*s, z*r-x*t, x*s-y*r)
                    normal = [sum(axis) for axis in zip(*(normals[i] for i in indices))]
                    self.assertGreater(sum(u*v for u, v in zip(face, normal)), 0, (name, faces))
                    faces += 1
            self.assertEqual(materials, {'ceramic_white', 'mesh_dark', 'metal_chrome', extra})
            self.assertEqual(len(points), len(normals))
            for axis in zip(*points):
                self.assertAlmostEqual(min(axis) + max(axis), 0, places=5)
            self.assertAlmostEqual(max(math.hypot(*p) for p in points), 1, places=5)
            self.assertTrue(8000 <= faces <= 25000)
            total += faces
        self.assertLessEqual(total, 25000)

    def test_android_reader(self):
        with tempfile.TemporaryDirectory() as work:
            probe = Path(work) / 'ReadPods.java'
            probe.write_text("""
package local.airpods.handoffprobe;
import java.io.FileInputStream;
class ReadPods {
    public static void main(String[] args) throws Exception {
        for (String file : args) {
            PodMesh m = new PodMesh(new FileInputStream(file));
            int size = 0;
            for (int count : m.counts) size += count;
            if (size != m.indices.remaining() || size < 24000) throw new AssertionError(file);
            while (m.indices.hasRemaining()) {
                int index = m.indices.get() & 65535;
                if (index * 6 + 5 >= m.vertices.remaining()) throw new AssertionError(file);
            }
        }
    }
}
""", encoding='utf-8')
            subprocess.run(['javac', '-d', work, str(probe),
                            str(APP / 'src/local/airpods/handoffprobe/PodMesh.java')], check=True)
            subprocess.run(['java', '-cp', work, 'local.airpods.handoffprobe.ReadPods',
                            str(RAW / 'earbuds.obj'), str(RAW / 'case.obj')], check=True)
