/** EN ↔ தமிழ் quick switch. Only UI words and trade names are translated: BOQ codes, marks, numbers and
 *  units are never translated, so a QS manager and a site supervisor read the same line. */
export type Lang = "en" | "ta";

const UI: Record<string, [string, string]> = {
  tagline: ["AI measures · Engine calculates · QS verifies", "AI அளக்கும் · இயந்திரம் கணக்கிடும் · QS சரிபார்க்கும்"],
  add: ["＋ Add drawing", "＋ வரைபடம் சேர்"],
  excel: ["Excel", "Excel"], pdf: ["Marked-up PDF", "குறியிட்ட PDF"],
  brief: ["Brief me (30s)", "சுருக்கம் கேள் (30s)"], stop: ["Stop", "நிறுத்து"],
  elements: ["Elements (nos)", "உறுப்புகள் (எண்)"], concrete: ["Concrete", "கான்கிரீட்"], excavation: ["Excavation", "மண் தோண்டுதல்"],
  formwork: ["Formwork", "ஷட்டரிங்"], rebar: ["Rebar", "கம்பி வேலை"], pending: ["Pending QS", "QS நிலுவை"],
  blocked: ["Blocked", "தடுக்கப்பட்டவை"], errors: ["Errors", "பிழைகள்"], aiconf: ["AI confidence", "AI நம்பகம்"],
  verified: ["Verified qty", "சரிபார்த்த அளவு"], rows: ["rows", "வரிகள்"],
  drawing: ["Drawing intelligence", "வரைபட நுண்ணறிவு"], draghint: ["drag = pan · Ctrl+wheel = zoom · click element", "இழு = நகர்த்து · Ctrl+சக்கரம் = பெரிதாக்கு · உறுப்பை சொடுக்கு"],
  stickers: ["stickers", "குறிகள்"],
  twin: ["2D → 3D digital twin", "2D → 3D டிஜிட்டல் இரட்டை"], twinhint: ["built only from ledger values · click a block to select", "லெட்ஜர் மதிப்புகளில் மட்டும் · தொகுதியை சொடுக்கு"],
  t_element: ["Element", "உறுப்பு"], t_lbd: ["LxBxD", "LxBxD அளவீடு"], desc: ["Description", "விவரம்"],
  lbdnote: ["Nos × L × B × D × factor, row by row. Same rows go to Excel with live formulas (⬇ LxBxD Excel).", "எண் × நீளம் × அகலம் × ஆழம் × காரணி — வரி வரியாக. இதே வரிகள் Excel-க்கு சூத்திரத்துடன் போகும்."], t_qto: ["QTO table", "QTO அட்டவணை"], t_cover: ["Coverage", "முழுமை"], t_qa: ["Missing / conflicts", "விடுபட்டவை / முரண்கள்"],
  t_summary: ["Summary", "சுருக்கம்"], t_delta: ["Revision Δ", "திருத்தம் Δ"], t_rules: ["Rules", "விதிகள்"], t_audit: ["Audit", "தணிக்கை"],
  verify: ["verify", "சரிபார்"], approve: ["approve", "ஒப்புதல்"], reject: ["reject", "நிராகரி"], reopen: ["reopen", "மீண்டும் திற"],
  trade: ["Trade", "வேலை"], qty: ["Qty", "அளவு"], boq: ["BOQ code", "BOQ குறியீடு"], status: ["Status", "நிலை"], unit: ["Unit", "அலகு"],
  calc: ["Calculation (traceable)", "கணக்கீடு (தடமறியக்கூடியது)"], dim: ["Dim", "அளவு"], value: ["Value", "மதிப்பு"], source: ["Source", "மூலம்"],
  readas: ["Read as / reference", "படித்தது / குறிப்பு"],
  // 4D
  fourd: ["4D build", "4D கட்டுமானம்"], play: ["Play", "இயக்கு"], pause: ["Pause", "இடைநிறுத்து"],
  cost: ["Cumulative cost", "மொத்த செலவு (இதுவரை)"], progress: ["Progress", "முன்னேற்றம்"], rates: ["Unit rates", "அலகு விலைகள்"],
  steel: ["Steel", "ஸ்டீல்"], conc: ["Concrete", "கான்கிரீட்"], matshare: ["Material share", "பொருள் பங்கு"],
  norates: ["Enter unit rates to see cost — rates stay in this browser only", "செலவு காண அலகு விலை உள்ளிடுக — விலைகள் இந்த உலாவியில் மட்டும்"],
  noitems: ["no items in this take-off", "இந்த அளவீட்டில் உருப்படி இல்லை"], currency: ["Currency", "நாணயம்"],
  save: ["Save", "சேமி"], close: ["Close", "மூடு"], live: ["LIVE", "நேரலை"], sound: ["sound", "ஒலி"],
};

/** trade key -> Tamil label (English labels come from the engine ledger) */
const TRADE_TA: Record<string, string> = {
  EXC_0_3: "மண் தோண்டுதல் 0-3 மீ", EXC_3_6: "மண் தோண்டுதல் 3-6 மீ", EXC_6_9: "மண் தோண்டுதல் 6-9 மீ", EXC_TR: "குழி (டிரெஞ்ச்) தோண்டுதல்",
  BACKFILL: "மண் நிரப்புதல்", DISPOSAL: "உபரி மண் அகற்றுதல்", PE: "PE ஷீட் விரிப்பு", LEAN: "லீன் கான்கிரீட் (PCC)",
  CONC_F: "கான்கிரீட் – அடித்தளம்", CONC_E: "கான்கிரீட் – பீடம்/சுவர்/பீம்/தளம்", GROUT: "க்ரௌட்",
  FW_F: "ஷட்டரிங் – அடித்தளம்", FW_P: "ஷட்டரிங் – பீடம்/சுவர்", FW_B: "ஷட்டரிங் – பீம்", FW_S: "ஷட்டரிங் – தளம் அடிப்பகுதி", FW_C: "ஷட்டரிங் – வளைவு",
  REBAR: "கம்பி வேலை (BBS இல்லையெனில் மதிப்பீடு)", UG_COAT: "நிலத்தடி பாதுகாப்பு பூச்சு", AG_COAT: "தரைமேல் பாதுகாப்பு பூச்சு",
  SELECT_FILL: "லீன் கீழ் தேர்ந்த மண் நிரப்பு", NS_GROUT: "பேஸ் பிளேட் கீழ் நான்-ஷ்ரிங்க் க்ரௌட்", ANCHOR_BOLTS: "ஆங்கர் போல்ட் (எண்ணிக்கை)",
};

/** element types (engine library names) -> Tamil */
const TYPE_TA: [RegExp, string][] = [
  [/ISOLATED FOOTING|FOOTING/, "அடித்தளம் (ஃபுட்டிங்)"], [/RAFT|MAT/, "ராஃப்ட் அடித்தளம்"], [/PEDESTAL/, "பீடம் (பெடஸ்டல்)"],
  [/PLINTH BEAM|BEAM/, "பீம் (உத்தரம்)"], [/WALL/, "சுவர்"], [/SLAB/, "தளம்"], [/COLUMN/, "தூண்"],
];

export const t = (k: string, lang: Lang) => (UI[k] ? UI[k][lang === "ta" ? 1 : 0] : k);
export const tradeLabel = (key: string, en: string, lang: Lang) => (lang === "ta" && TRADE_TA[key]) ? TRADE_TA[key] : en;
export const typeLabel = (type: string, lang: Lang) => {
  if (lang !== "ta") return type;
  const hit = TYPE_TA.find(([r]) => r.test(type)); return hit ? `${hit[1]} · ${type}` : type;
};
