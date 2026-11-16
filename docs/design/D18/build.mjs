import { build } from "esbuild"; import fs from "fs";
const r = await build({ entryPoints:["src/main.tsx"], bundle:true, minify:true, write:false,
  define:{"process.env.NODE_ENV":'"production"'} });
const js = r.outputFiles[0].text.replace(/<\/script>/g,"<\\/script>");
const css = fs.readFileSync("style.css","utf8");
fs.mkdirSync("dist",{recursive:true});
fs.writeFileSync("dist/index.html",
 `<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>peak UI 시안 v0.4.4 (검토 전)</title><style>${css}</style></head><body><div id="root"></div><script>${js}</script></body></html>`);
console.log("dist/index.html written");
