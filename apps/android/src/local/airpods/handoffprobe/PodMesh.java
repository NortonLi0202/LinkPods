package local.airpods.handoffprobe;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;

/** The restricted OBJ format written by tools/pod_models.py. One index per position/normal pair. */
final class PodMesh {
    private static final List<String> MATERIALS = Arrays.asList(
            "ceramic_white", "silicone_tip", "mesh_dark", "metal_chrome", "led_dot");

    final FloatBuffer vertices;
    final ShortBuffer indices;
    final int[] counts = new int[MATERIALS.size()];

    PodMesh(InputStream stream) throws IOException {
        // Group indices by material so both buds need only four draw calls together.
        short[][] groups = new short[counts.length][256];
        float[] data = new float[6 * 1024];
        int positions = 0, normals = 0, material = -1, total = 0;
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(stream, StandardCharsets.US_ASCII))) {
            String line;
            while ((line = reader.readLine()) != null) {
                if (line.startsWith("v ") || line.startsWith("vn ")) {
                    boolean normal = line.charAt(1) == 'n';
                    int offset = normal ? 6 * normals++ + 3 : 6 * positions++;
                    if (offset + 3 > data.length) data = Arrays.copyOf(data, data.length * 2);
                    int start = normal ? 3 : 2;
                    for (int axis = 0; axis < 3; axis++) {
                        int end = axis == 2 ? line.length() : line.indexOf(' ', start);
                        data[offset + axis] = Float.parseFloat(line.substring(start, end));
                        start = end + 1;
                    }
                } else if (line.startsWith("usemtl ")) {
                    material = MATERIALS.indexOf(line.substring(7));
                    if (material < 0) throw new IOException("Unknown material");
                } else if (line.startsWith("f ")) {
                    if (material < 0) throw new IOException("Missing material");
                    short[] group = groups[material];
                    if (counts[material] + 3 > group.length) {
                        group = groups[material] = Arrays.copyOf(group, group.length * 2);
                    }
                    int start = 2;
                    for (int corner = 0; corner < 3; corner++) {
                        int end = line.indexOf('/', start);
                        int index = Integer.parseInt(line.substring(start, end)) - 1;
                        if (index < 0 || index >= positions || index > 65535) throw new IOException("Invalid index");
                        group[counts[material]++] = (short) index;
                        // The generator emits i//i. Verify the match in the host asset test.
                        start = line.indexOf(' ', end) + 1;
                    }
                    total += 3;
                }
            }
        }
        if (positions != normals || total == 0) throw new IOException("Incomplete mesh");
        vertices = ByteBuffer.allocateDirect(positions * 24).order(ByteOrder.nativeOrder()).asFloatBuffer();
        vertices.put(data, 0, positions * 6).flip();
        indices = ByteBuffer.allocateDirect(total * 2).order(ByteOrder.nativeOrder()).asShortBuffer();
        for (int i = 0; i < counts.length; i++) indices.put(groups[i], 0, counts[i]);
        indices.flip();
    }
}
