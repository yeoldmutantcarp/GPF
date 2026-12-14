const fs = require("node:fs/promises");
const path = require("node:path");
const sharp = require("sharp");

async function main() {
  const root = path.resolve(__dirname, "..");
  const sourceSvg = path.join(root, "assets", "favicon.svg");
  const buildDir = path.join(root, "build");
  const outputIco = path.join(buildDir, "icon.ico");

  await fs.mkdir(buildDir, { recursive: true });

  // Render the actual GPF vector logo at the Windows high-resolution size.
  const png = await sharp(sourceSvg, { density: 768 })
    .resize(256, 256, { fit: "contain", background: { r: 17, g: 21, b: 34, alpha: 1 } })
    .png()
    .toBuffer();

  // png-to-ico produces the standard Windows ICO directory and multi-size
  // entries from the 256x256 PNG; no hand-built ICO binary offsets are used.
  const imported = await import("png-to-ico");
  const pngToIco = imported.default || imported;
  const ico = await pngToIco(png);
  if (!Buffer.isBuffer(ico) || ico.length < 1000) {
    throw new Error("The generated Windows icon is empty or invalid.");
  }

  // Check the ICO header and ensure it contains a 256x256 resource.
  if (ico.readUInt16LE(0) !== 0 || ico.readUInt16LE(2) !== 1) {
    throw new Error("Generated icon does not have a valid ICO header.");
  }
  const imageCount = ico.readUInt16LE(4);
  let has256 = false;
  for (let i = 0; i < imageCount; i += 1) {
    const entry = 6 + i * 16;
    if (entry + 16 > ico.length) throw new Error("Truncated ICO image directory.");
    const width = ico[entry] || 256;
    const height = ico[entry + 1] || 256;
    const size = ico.readUInt32LE(entry + 8);
    const offset = ico.readUInt32LE(entry + 12);
    if (offset + size > ico.length) throw new Error("ICO image data extends beyond the file.");
    if (width === 256 && height === 256) has256 = true;
  }
  if (!has256) throw new Error("Windows icon must include a 256x256 image.");
  await fs.writeFile(outputIco, ico);
  console.log("Generated Windows GPF icon:", outputIco, "|", imageCount, "sizes |", ico.length, "bytes");
}

main().catch(error => {
  console.error("Could not generate the Windows GPF icon:", error);
  process.exitCode = 1;
});
