// Render actual KiCad SVG exports using the existing host's Sharp dependency.
// No package installation or circuit editing takes place here.
const fs = require('node:fs');
const path = require('node:path');
const sharp = require('sharp');

async function main() {
  const dir = process.argv[2] ? path.resolve(process.argv[2]) : path.resolve(__dirname, '../output/electronics/kicad_native');
  for (const file of fs.readdirSync(dir).filter(file => file.endsWith('.svg'))) {
    await sharp(path.join(dir, file), { density: 140 })
      .resize({ width: 2400 }).png().toFile(path.join(dir, file.replace(/\.svg$/, '.png')));
    process.stdout.write(`Rendered ${file}\n`);
  }
}
main().catch(error => { process.stderr.write(String(error)); process.exitCode = 1; });
