// Issues a one-time token so the browser can upload a large drawing straight to Vercel Blob (temporary; deleted after processing).
import { handleUpload, type HandleUploadBody } from "@vercel/blob/client";
import { NextResponse } from "next/server";

export async function POST(request: Request) {
  const body = (await request.json()) as HandleUploadBody;
  try {
    const json = await handleUpload({
      body, request,
      onBeforeGenerateToken: async (_path, clientPayload) => {
        const want = process.env.QTOAI_ACCESS_KEY;
        if (want && clientPayload !== want) throw new Error("access key required");
        return { allowedContentTypes: ["application/pdf", "application/octet-stream", "image/vnd.dxf", "application/dxf", "image/vnd.dwg"],
          maximumSizeInBytes: 200 * 1024 * 1024, addRandomSuffix: true };
      },
      onUploadCompleted: async () => { /* nothing stored by us */ },
    });
    return NextResponse.json(json);
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 400 });
  }
}
