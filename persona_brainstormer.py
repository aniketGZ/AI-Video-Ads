"""
Persona & Creative Signal Brainstorming Agent (Meta Advantage+ Ready)

Takes brand intelligence (URL analysis, USPs, proof bank, demographics) and competitor
creative-angle insights (never layout copying) to mind-map:
  1. USP Ad Groups (3-5 distinct value propositions from the brand URL)
  2. Diverse Target Personas per USP (age, occupation, lifestyle, hobbies & passions)
  3. Meta Advantage+ Creative Signals (how Meta's Andromeda / Advantage+ delivery
     matches each distinct motivational & visual angle to high-intent pockets)
  4. Concrete Creative Angles rooted in each persona's hobbies & everyday moments
"""

import asyncio
import json
import logging
from typing import Any, Dict, List
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

TEXT_MODEL = "gemini-3.6-flash"


class MetaAdvantageSignal(BaseModel):
    signal_category: str = Field(
        description="e.g. 'Hobby & Passion Signal', 'Life-Moment Intent Signal', 'Functional Proof Signal', 'Aspirational Identity Signal'"
    )
    diversification_lever: str = Field(
        description="One of: 'Motivational Angle', 'Visual Context', 'Format & Pacing'"
    )
    algorithm_rationale: str = Field(
        description="How Meta Advantage+ uses this creative angle as a targeting signal to find this pocket of buyers without manual interest targeting"
    )
    recommended_formats: List[str] = Field(
        description="2-3 recommended Meta formats, e.g. ['9:16 Reels UGC', '4:5 Lifestyle Static']"
    )


class BrainstormCreativeAngle(BaseModel):
    angle_id: str = Field(description="Short ID like A1, A2")
    hobby_hook: str = Field(description="The specific hobby, passion, or lifestyle moment this angle taps into")
    headline: str = Field(description="Punchy ad headline <= 6 words")
    hook_line: str = Field(description="First-second scroll-stopping hook line")
    creative_direction: str = Field(
        description="Pure creative/scene/storytelling direction tailored to this persona's hobby & lifestyle (no rigid template jargon)"
    )
    cta: str = Field(description="Action-oriented CTA <= 3 words")


class PersonaNode(BaseModel):
    persona_id: str = Field(description="e.g. P1, P2")
    persona_name: str = Field(description="Realistic persona label, e.g. 'PC Gamer & Builder' or 'Bedroom Musician'")
    age_range: str = Field(description="e.g. '21-29'")
    occupation: str = Field(description="Realistic occupation")
    lifestyle: str = Field(description="1-sentence snapshot of their daily lifestyle")
    hobbies: List[str] = Field(description="7-10 specific hobbies, passions, subcultures, or weekend interests")
    pain_point: str = Field(description="What holds them back right now")
    buying_trigger: str = Field(description="Exact moment they decide to try/buy this brand")
    meta_signal: MetaAdvantageSignal
    creative_angles: List[BrainstormCreativeAngle] = Field(
        description="3-4 distinct creative angles built around their hobbies and lifestyle"
    )


class UspAdGroup(BaseModel):
    usp_id: str = Field(description="e.g. USP1, USP2, USP3")
    usp_title: str = Field(description="Short USP pillar name from the brand URL")
    core_promise: str = Field(description="1-sentence value proposition")
    proof_point: str = Field(default="", description="Stated proof or offer from the site, if any")
    personas: List[PersonaNode] = Field(description="4-5 diverse target personas unlocked by this USP")


class MindMapSummary(BaseModel):
    total_usps: int
    total_personas: int
    total_hobbies: int
    total_angles: int
    advantage_plus_strategy: str = Field(
        description="1-2 sentence summary of how creative diversification across these personas powers Meta Advantage+ delivery"
    )


class BrainstormResult(BaseModel):
    brand_name: str
    usp_groups: List[UspAdGroup]
    summary: MindMapSummary


async def brainstorm_personas(
    client: genai.Client,
    intelligence: Dict[str, Any],
) -> Dict[str, Any]:
    """Run the Persona & Meta Advantage+ Creative Signal Brainstorming Agent."""
    brand = intelligence.get("brand_name") or "the brand"
    product = intelligence.get("product_name") or "the product"
    category = intelligence.get("product_category") or ""
    benefits = intelligence.get("key_benefits") or []
    proof_bank = intelligence.get("proof_bank") or []
    comp_angles = (intelligence.get("competitor_takeaways") or {})
    demo = intelligence.get("demographics") or {}
    aud = intelligence.get("audience") or {}
    raw_research = intelligence.get("raw_research") or ""
    raw_comp = intelligence.get("competitor_research") or ""
    url_hint = intelligence.get("url") or ""

    proof_lines = "\n".join(
        f"- [{c.get('id')}] {c.get('claim')}"
        for c in proof_bank[:10]
        if isinstance(c, dict) and c.get("claim")
    ) or "- (rely strictly on stated benefits; never invent stats, ratings, or discounts)"

    comp_angle_brief = (
        f"Competitor research:\n{raw_comp[:2500]}"
        if raw_comp else
        (
            f"Competitor angles observed (use ONLY as creative-angle context, NEVER copy layouts): "
            f"winning={comp_angles.get('winning_patterns', [])[:5]}; "
            f"saturated={comp_angles.get('saturated_angles', [])[:5]}; "
            f"whitespace={comp_angles.get('whitespace', [])[:5]}"
        )
    )

    brand_context_block = (
        f"BRAND URL: {url_hint}\nBRAND & MARKET RESEARCH:\n{raw_research[:6000]}\n\n"
        if raw_research else
        (
            f"BRAND BENEFITS / USPs:\n" + "\n".join(f"- {b}" for b in benefits[:8]) + "\n\n"
            f"VERIFIED PROOF BANK:\n{proof_lines}\n\n"
            f"MARKET & DEMOGRAPHICS: {json.dumps(demo, ensure_ascii=False)}\n"
            f"AUDIENCE PAINS & DESIRES: {json.dumps(aud, ensure_ascii=False)}\n"
        )
    )

    prompt = (
        f"You are a Meta Advantage+ Creative Strategist & Consumer Psychologist for {brand} ({product}, {category}).\n\n"
        "In Meta Advantage+ (Andromeda) campaigns, the CREATIVE IS THE TARGETING. Broad delivery finds "
        "different buyer pockets when you feed it genuinely diverse motivational angles, hobbies, lifestyles, "
        "and visual contexts.\n\n"
        f"{brand_context_block}"
        f"{comp_angle_brief}\n\n"
        "TASK:\n"
        "1. Group the brand's strongest USPs from the URL into 5 to 6 distinct USP Ad Groups (usp_groups).\n"
        "2. For EACH USP Ad Group, mind-map 4 to 5 diverse, realistic Target Personas (20-28 personas total across the campaign) "
        "spanning different walks of life, subcultures, hobbies, and passions. Think laterally—for example, if it's a personal loan/credit app, "
        "one persona might be a 'PC Gamer & Custom Rig Builder' ('Don't wait to build your dream gaming PC — check your credit line'), "
        "another an 'Indie Musician' ('Don't wait to follow your passion — get that guitar today'), another a 'Home Baker / Side-Hustler', "
        "another a 'Weekend Cyclist & Gearhead', another a 'Film Photography & Travel Creator', etc.\n"
        "3. For each persona, list 7-10 concrete hobbies/passions/subcultures/weekend interests, their lifestyle, their buying trigger, and the exact "
        "Meta Advantage+ Creative Signal (why this hobby/motivation helps Meta's algorithm isolate a fresh non-overlapping audience pocket).\n"
        "4. Write 3-4 concise, scroll-stopping Creative Angles per persona (60-100+ angles total) tied directly to their different hobbies and everyday moments.\n"
        "5. Never invent fake numbers, ratings, or unstated discounts. Keep headlines <= 6 words and CTAs <= 3 words."
    )

    resp = await asyncio.to_thread(
        client.models.generate_content,
        model=TEXT_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=BrainstormResult,
            temperature=0.8,
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )
    data = json.loads(resp.text)

    # Recompute exact summary counts so UI badges are always accurate
    groups = data.get("usp_groups") or []
    personas = [p for g in groups for p in (g.get("personas") or [])]
    hobbies = {h.strip().lower() for p in personas for h in (p.get("hobbies") or []) if h}
    angles = [a for p in personas for a in (p.get("creative_angles") or [])]
    data.setdefault("summary", {})
    data["summary"]["total_usps"] = len(groups)
    data["summary"]["total_personas"] = len(personas)
    data["summary"]["total_hobbies"] = len(hobbies)
    data["summary"]["total_angles"] = len(angles)
    return data
