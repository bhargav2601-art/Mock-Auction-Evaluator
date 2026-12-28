import csv
import io
import json
from typing import Any

from openpyxl import load_workbook
from rapidfuzz import fuzz, process
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models import EvaluationSnapshot, Player
from app.services.identity_resolver import normalize_name


def parse_squad_import(
    db: Session,
    content_bytes: bytes,
    filename: str = "",
    raw_text: str = "",
) -> dict[str, Any]:
    """
    Parse squad imports from CSV, Excel (.xlsx), JSON, or pasted text.
    Matches against verified DB players and flags duplicates & ambiguous names
    so users confirm identity rather than silently picking the wrong player.
    """
    rows: list[dict[str, Any]] = []
    fn = filename.lower()

    if raw_text and not content_bytes:
        stripped = raw_text.strip()
        if stripped.startswith("[") or stripped.startswith("{"):
            data = json.loads(stripped)
            items = data if isinstance(data, list) else data.get("players", [])
            for it in items:
                if isinstance(it, str):
                    rows.append({"name": it.strip()})
                elif isinstance(it, dict):
                    rows.append({
                        "name": str(it.get("name") or it.get("player") or "").strip(),
                        "price_crore": it.get("price_crore") or it.get("price"),
                        "acquisition_type": it.get("acquisition_type", "auction"),
                    })
        else:
            for line in stripped.splitlines():
                ln = line.strip().lstrip("-*•0123456789.) ")
                if not ln:
                    continue
                if "," in ln:
                    parts = [p.strip() for p in ln.split(",")]
                    price = None
                    if len(parts) > 1:
                        try:
                            price = float(parts[1])
                        except ValueError:
                            price = None
                    rows.append({"name": parts[0], "price_crore": price})
                else:
                    rows.append({"name": ln})
    elif fn.endswith(".json"):
        data = json.loads(content_bytes.decode("utf-8", errors="replace"))
        items = data if isinstance(data, list) else data.get("players", [])
        for it in items:
            if isinstance(it, str):
                rows.append({"name": it.strip()})
            elif isinstance(it, dict):
                rows.append({
                    "name": str(it.get("name") or it.get("player") or "").strip(),
                    "price_crore": it.get("price_crore") or it.get("price"),
                    "acquisition_type": it.get("acquisition_type", "auction"),
                })
    elif fn.endswith(".xlsx") or fn.endswith(".xls"):
        wb = load_workbook(io.BytesIO(content_bytes), read_only=True, data_only=True)
        ws = wb.active
        header = None
        for r in ws.iter_rows(values_only=True):
            if not any(r):
                continue
            if header is None:
                header = [str(x or "").strip().lower() for x in r]
                continue
            rec = dict(zip(header, r))
            nm = str(rec.get("name") or rec.get("player") or rec.get("player_name") or "").strip()
            if nm:
                rows.append({"name": nm, "price_crore": rec.get("price_crore") or rec.get("price")})
    else:
        text = content_bytes.decode("utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        if reader.fieldnames and any(h.lower() in ("name", "player", "player_name") for h in reader.fieldnames):
            for rec in reader:
                lrec = {k.lower().strip(): v for k, v in rec.items() if k}
                nm = str(lrec.get("name") or lrec.get("player") or lrec.get("player_name") or "").strip()
                if nm:
                    rows.append({"name": nm, "price_crore": lrec.get("price_crore") or lrec.get("price")})
        else:
            for line in text.splitlines():
                nm = line.strip()
                if nm:
                    rows.append({"name": nm})

    # Resolve names against verified DB players
    players = db.query(Player).all()
    choices = {p.id: normalize_name(p.official_name) for p in players}
    pmap = {p.id: p for p in players}
    exact_norm: dict[str, list[Player]] = {}
    for p in players:
        exact_norm.setdefault(normalize_name(p.official_name), []).append(p)
        exact_norm.setdefault(normalize_name(p.unique_name), []).append(p)

    matched = []
    ambiguous = []
    unmatched = []
    duplicates = []
    seen_ids: set[int] = set()

    for row in rows:
        raw_nm = row["name"]
        nrm = normalize_name(raw_nm)
        if not nrm:
            continue
        price = None
        if row.get("price_crore") not in (None, ""):
            try:
                price = float(row["price_crore"])
            except Exception:
                price = None

        exact = exact_norm.get(nrm, [])
        # Deduplicate exact by player.id
        exact_uniq = list({p.id: p for p in exact}.values())
        if len(exact_uniq) == 1:
            p = exact_uniq[0]
            if p.id in seen_ids:
                duplicates.append({"input_name": raw_nm, "player_id": p.id, "official_name": p.official_name})
                continue
            seen_ids.add(p.id)
            matched.append({
                "input_name": raw_nm,
                "player_id": p.id,
                "official_name": p.official_name,
                "primary_role": p.primary_role,
                "is_overseas": p.is_overseas,
                "overall_rating": p.overall_rating,
                "price_crore": price,
                "confidence": 100.0,
            })
        elif len(exact_uniq) > 1:
            ambiguous.append({
                "input_name": raw_nm,
                "reason": "Multiple distinct players share this exact name — confirmation required.",
                "candidates": [
                    {
                        "id": p.id, "official_name": p.official_name, "unique_name": p.unique_name,
                        "nationality": p.nationality, "total_t20_matches": p.total_t20_matches,
                        "overall_rating": p.overall_rating,
                    }
                    for p in sorted(exact_uniq, key=lambda x: x.total_t20_matches, reverse=True)[:5]
                ],
            })
        else:
            hits = process.extract(nrm, choices, scorer=fuzz.WRatio, limit=5)
            good = [(sc, pid) for _, sc, pid in hits if sc >= 72]
            if len(good) == 1 and good[0][0] >= 88:
                p = pmap[good[0][1]]
                if p.id in seen_ids:
                    duplicates.append({"input_name": raw_nm, "player_id": p.id, "official_name": p.official_name})
                    continue
                seen_ids.add(p.id)
                matched.append({
                    "input_name": raw_nm,
                    "player_id": p.id,
                    "official_name": p.official_name,
                    "primary_role": p.primary_role,
                    "is_overseas": p.is_overseas,
                    "overall_rating": p.overall_rating,
                    "price_crore": price,
                    "confidence": round(float(good[0][0]), 1),
                })
            elif good:
                ambiguous.append({
                    "input_name": raw_nm,
                    "reason": "Fuzzy match returned candidate(s) — confirmation required.",
                    "candidates": [
                        {
                            "id": pmap[pid].id, "official_name": pmap[pid].official_name,
                            "unique_name": pmap[pid].unique_name, "nationality": pmap[pid].nationality,
                            "total_t20_matches": pmap[pid].total_t20_matches,
                            "overall_rating": pmap[pid].overall_rating, "match_score": round(float(sc), 1),
                        }
                        for sc, pid in good
                    ],
                })
            else:
                unmatched.append({"input_name": raw_nm})

    return {
        "total_rows": len(rows),
        "matched": matched,
        "ambiguous": ambiguous,
        "unmatched": unmatched,
        "duplicates": duplicates,
    }


def export_evaluation_csv(snapshot: EvaluationSnapshot) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Rank", "Team", "Code", "Total Score (/100)", "V1 Score", "V2 Score", "Confidence", "Compliance Status", "Eligibility Warnings",
        "Top Order", "Middle Order", "Finishing",
        "PP Bowling", "Mid Bowling", "Death Bowling",
        "All-Rounders", "Recent Form", "Balance", "Bench/Impact",
        "Win Prob (%)", "Playoff Prob (%)",
    ])
    sim_map = {}
    if snapshot.simulation_results and snapshot.simulation_results.get("teams"):
        sim_map = {t["team_id"]: t for t in snapshot.simulation_results["teams"]}
    for te in sorted(snapshot.team_evaluations, key=lambda x: x.rank):
        cs = te.category_scores
        st = sim_map.get(te.team_id, {})
        ts = te.tactical_summary or {}
        comp_status = ts.get("compliance_status") or ("strict_legal" if te.is_legal_xi else "provisional_non_compliant")
        warns = "; ".join(ts.get("eligibility_warnings") or [])
        writer.writerow([
            te.rank, te.team_name, te.team_code, round(te.total_score, 2),
            ts.get("v1_score", round(te.total_score, 2)), ts.get("v2_score", round(te.total_score, 2)),
            round(te.confidence_score, 3), comp_status, warns,
            round(cs["top_order_batting"]["score"], 2), round(cs["middle_order_batting"]["score"], 2),
            round(cs["finishing_ability"]["score"], 2), round(cs["powerplay_bowling"]["score"], 2),
            round(cs["middle_overs_bowling"]["score"], 2), round(cs["death_bowling"]["score"], 2),
            round(cs["all_rounders"]["score"], 2), round(cs["recent_t20_form"]["score"], 2),
            round(cs["team_balance_flexibility"]["score"], 2), round(cs["bench_impact_player"]["score"], 2),
            st.get("win_probability_pct", ""), st.get("playoff_probability_pct", ""),
        ])
    return buf.getvalue().encode("utf-8")


def export_evaluation_pdf(snapshot: EvaluationSnapshot) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, topMargin=0.55 * inch, bottomMargin=0.55 * inch)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Heading1"], textColor=colors.HexColor("#0f172a"), fontSize=18, spaceAfter=6)
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], textColor=colors.HexColor("#475569"), fontSize=9, spaceAfter=12)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], textColor=colors.HexColor("#0f172a"), fontSize=12, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("Body", parent=styles["Normal"], textColor=colors.HexColor("#1e293b"), fontSize=9, leading=13)

    story = []
    story.append(Paragraph("IPL Squad Intelligence — Final Evaluation Report", title_style))
    story.append(Paragraph(
        f"Snapshot #{snapshot.id} &nbsp;|&nbsp; Methodology: {snapshot.methodology_version} &nbsp;|&nbsp; "
        f"Data Cutoff: {snapshot.statistical_cutoff_date or 'N/A'} &nbsp;|&nbsp; "
        f"Data Source: Cricsheet ODC-By 1.0",
        sub_style,
    ))

    if snapshot.ai_summary:
        story.append(Paragraph("Executive Verdict", h2))
        story.append(Paragraph(snapshot.ai_summary.get("narrative", ""), body))
        story.append(Spacer(1, 8))

    story.append(Paragraph("Leaderboard & Category Scorecard (/100)", h2))
    sim_map = {t["team_id"]: t for t in (snapshot.simulation_results or {}).get("teams", [])}
    tdata = [["Rank", "Team", "Score", "Top", "Mid", "Fin", "PP", "MidB", "Death", "AR", "Form", "Bal", "B/I", "Win%"]]
    for te in sorted(snapshot.team_evaluations, key=lambda x: x.rank):
        cs = te.category_scores
        st = sim_map.get(te.team_id, {})
        tdata.append([
            str(te.rank),
            te.team_code,
            f"{te.total_score:.2f}",
            f"{cs['top_order_batting']['score']:.1f}",
            f"{cs['middle_order_batting']['score']:.1f}",
            f"{cs['finishing_ability']['score']:.1f}",
            f"{cs['powerplay_bowling']['score']:.1f}",
            f"{cs['middle_overs_bowling']['score']:.1f}",
            f"{cs['death_bowling']['score']:.1f}",
            f"{cs['all_rounders']['score']:.1f}",
            f"{cs['recent_t20_form']['score']:.1f}",
            f"{cs['team_balance_flexibility']['score']:.1f}",
            f"{cs['bench_impact_player']['score']:.1f}",
            f"{st.get('win_probability_pct', '-')}%",
        ])
    t = Table(tdata, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
    ]))
    story.append(t)

    story.append(Paragraph("Playing XIs (Legal &amp; Provisional)", h2))
    for te in sorted(snapshot.team_evaluations, key=lambda x: x.rank):
        bal = te.playing_xis.get("balanced", {})
        names = ", ".join(
            f"{p.get('batting_order', '?')}. {p['official_name']}" + (" (OS)" if p.get("is_overseas") else "")
            for p in bal.get("playing_xi", [])
        )
        imp = bal.get("best_impact_player")
        imp_txt = f" | Impact Player: {imp['official_name']}" if imp else ""
        warns = (te.tactical_summary or {}).get("eligibility_warnings") or []
        badge = "" if te.is_legal_xi else f" <i>[PROVISIONAL — {'; '.join(warns)}]</i>"
        story.append(Paragraph(f"<b>#{te.rank} {te.team_name} ({te.total_score:.2f}/100){badge}:</b> {names}{imp_txt}", body))
        story.append(Spacer(1, 4))

    story.append(Paragraph("Independent Verification Status", h2))
    vr = snapshot.verification_report or {}
    story.append(Paragraph(
        f"Status: <b>{vr.get('overall_status', 'unknown').upper()}</b> | "
        f"Close-margin (&lt;3 pts) audit: {'YES' if vr.get('close_margin_triggered') else 'NO'}",
        body,
    ))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Attribution: Ball-by-ball match statistics sourced from Cricsheet (https://cricsheet.org/) under the Open Data Commons Attribution License (ODC-By 1.0). "
        "Probabilistic forecasts represent scenario estimates and not guaranteed outcomes.",
        sub_style,
    ))

    doc.build(story)
    return buf.getvalue()
