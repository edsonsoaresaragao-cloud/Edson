/** Reproduces the 12 individual component renders from the same geometry used by the interactive. */
import { build } from "esbuild";
import { chromium } from "playwright";
import chromiumBinary from "@sparticuz/chromium";
import { createServer } from "node:http";
import { mkdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
const root = process.cwd(),
  output = resolve(root, "public/images/battery");
const client = `
import * as T from 'three';
import {buildBatteryModel} from './src/lib/battery-model';
import {initialBatteryState} from './src/lib/battery-parts';
import {createAutomotiveStudio,fitStudioCamera,visibleModelBounds} from './src/lib/automotive-studio';
const renderer=new T.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:true});
renderer.setPixelRatio(1);document.body.append(renderer.domElement);
const scene=new T.Scene();scene.background=new T.Color(0xe7edf1);
const camera=new T.PerspectiveCamera(34,1,.01,100),studio=createAutomotiveStudio(renderer,scene),model=buildBatteryModel();scene.add(model.group);
window.renderBatteryArtwork=(id)=>{
 const overview=id===0;
 renderer.setSize(overview?1200:640,overview?800:640);
 model.update(0,{...initialBatteryState,selected:0,explosion:overview?.72:0,cutaway:true});
 model.parts.forEach(p=>p.visible=overview||p.userData.part===id);
 model.group.getObjectByName('external-electron-flow').visible=false;
 const bounds=visibleModelBounds(model.group);
 const direction=overview?new T.Vector3(8,4,7):[8,9,11,12].includes(id)?new T.Vector3(9,1.4,4):new T.Vector3(7,4.5,8);
 fitStudioCamera(camera,bounds,overview?1.5:1,direction,.83);studio.fit(bounds);studio.render(camera);
 return renderer.domElement.toDataURL('image/png').split(',')[1];
};window.artworkReady=true;
`;
const bundle = await build({
  stdin: { contents: client, resolveDir: root, loader: "ts" },
  bundle: true,
  write: false,
  platform: "browser",
  format: "iife",
  target: "es2022",
  minify: true,
});
const server = createServer((req, res) => {
  if (req.url === "/bundle.js") {
    res.setHeader("Content-Type", "text/javascript");
    res.end(bundle.outputFiles[0].contents);
  } else if (req.url === "/") {
    res.setHeader("Content-Type", "text/html");
    res.end(
      '<!doctype html><title>Battery artwork render</title><body style="margin:0"><script src="/bundle.js"></script>',
    );
  } else {
    res.statusCode = 404;
    res.end();
  }
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
let browser;
try {
  browser = await chromium.launch({
    executablePath:
      process.env.CHROMIUM_PATH || (await chromiumBinary.executablePath()),
    args: chromiumBinary.args.filter(
      (a) => !["--single-process", "--disable-web-security"].includes(a),
    ),
  });
  const page = await browser.newPage({
    viewport: { width: 1200, height: 800 },
  });
  page.on("pageerror", (e) => {
    throw e;
  });
  await page.goto("http://127.0.0.1:" + server.address().port);
  await page.waitForFunction(() => window.artworkReady);
  await mkdir(output, { recursive: true });
  for (let id = 0; id <= 12; id++) {
    const data = await page.evaluate(
      (id) => window.renderBatteryArtwork(id),
      id,
    );
    await writeFile(
      resolve(
        output,
        id === 0
          ? "overview.png"
          : `component-${String(id).padStart(2, "0")}.png`,
      ),
      Buffer.from(data, "base64"),
    );
    console.log(id === 0 ? "Overview rendered." : `Component ${id} rendered.`);
  }
} finally {
  await browser?.close();
  await new Promise((resolve) => server.close(resolve));
}
