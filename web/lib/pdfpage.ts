/** Render the plan page of the user's PDF in the browser (cloud mode): the drawing image never travels back from the server. */
export async function renderFirstPage(file: File, dpi = 110, pageIndex = 0): Promise<string | null> {
  try {
    const pdfjs = await import("pdfjs-dist");
    pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
    const doc = await pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()) }).promise;
    const page = await doc.getPage(Math.min(doc.numPages, pageIndex + 1));
    const vp = page.getViewport({ scale: dpi / 72 });
    const c = document.createElement("canvas"); c.width = Math.round(vp.width); c.height = Math.round(vp.height);
    const ctx = c.getContext("2d")!; ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
    // intent "print" renders without requestAnimationFrame, so it also finishes in a background / occluded window
    await page.render({ canvasContext: ctx, viewport: vp, intent: "print" }).promise;
    const blob: Blob | null = await new Promise(res => c.toBlob(res, "image/png"));
    doc.destroy();
    return blob ? URL.createObjectURL(blob) : null;
  } catch { return null; }
}
