// Deletes the temporary upload as soon as the engine has read it.
import { del } from "@vercel/blob";
import { NextResponse } from "next/server";

export async function POST(request: Request) {
  const want = process.env.QTOAI_ACCESS_KEY;
  if (want && request.headers.get("x-qtoai-key") !== want) return NextResponse.json({ error: "access key required" }, { status: 401 });
  const { url } = await request.json();
  if (typeof url !== "string" || !new URL(url).hostname.endsWith(".blob.vercel-storage.com")) return NextResponse.json({ error: "bad url" }, { status: 400 });
  await del(url);
  return NextResponse.json({ ok: true });
}
