"""
A6 Static Prompt Writer & A7 Video Script Writer

A6: Static Prompt Writer
- Takes StaticBrief objects from A5 Creative Strategist.
- The copy (headline, CTA, primary text, meta headline) is used WORD FOR WORD.
- Writes one prompt per aspect ratio (1:1, 4:5, 9:16).
- Combines product lock v2 verbatim, brand kit, logo rules, and layout templates/references.
- Runs in parallel batches of 5 briefs.
- Implements rewrite_static() for A8 critic loops.

A7: Video Script Writer
- Takes VideoBrief objects from A5 Creative Strategist.
- The hook and voiceover are used WORD FOR WORD.
- Expands the brief into a beat-by-beat timeline script (hook -> demo/proof -> CTA).
- Writes the Omni Flash 1.2 prompt beat-by-beat using <IMAGE_REF_i> product locks.
- Runs in parallel batches of 5 briefs.
- Implements rewrite_video() for A8 critic loops.
"""

import os
import re
import json
import asyncio
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

from ad_templates import (
    TEMPLATES,
    MAX_CTA_WORDS,
    detect_brand_mode,
    templates_for_mode,
    resolve_template_id,
    short_headline,
)
from meta_creative_engine import NO_FABRICATED_CLAIMS_RULE, build_native_in_image_ad_prompt
from creative_strategist import StaticBrief, VideoBrief
from media_utils import sanitize_visual_prompt, sanitize_device_actions, hex_to_color_name, sanitize_video_prompt, NO_END_SCREEN_LINE, NO_END_SCREEN_AVOID

logger = logging.getLogger(__name__)

TEXT_MODEL = "gemini-3.6-flash"
VIDEO_DURATION_S = 15
MAX_VIDEO_PRODUCTS = 4


# ---------------------------------------------------------------------------
# Schemas for Model Calls
# ---------------------------------------------------------------------------
class StaticSceneDetail(BaseModel):
    brief_id: str
    concept_type: str = Field(
        description="Chosen concept: Object Substitution / Metaphor, Macro Micro-Interaction, Ingredient-as-Environment, Visceral Sensory Close-Up, or Z-Axis Depth Layering"
    )
    tension: str = Field(
        description="Chosen tension: Quiet negative space vs. bold hero object, Obsidian dark mode vs. one razor-sharp accent color, or Warm organic texture vs. crisp geometric precision"
    )
    final_prompt: str = Field(
        description="Complete 6-part image-generation prompt (Format & Framing -> Concept & Subject -> Environment & Negative Space -> Lighting & Color Palette -> Typography & Verbatim Text -> Cleanliness Guardrail)"
    )


class StaticBatchArtDirection(BaseModel):
    scenes: List[StaticSceneDetail]


class VideoBeatExpanded(BaseModel):
    time: str = Field(description="Timestamp, e.g. '0-3s', '3-8s', '8-12s', '12-15s'")
    visual: str = Field(description="Camera action, subject movement, and product interaction")
    on_screen_text: str = Field(default="", description="Overlay text, <= 5 words")
    audio: str = Field(description="Sound effect, ambient track, or spoken VO segment")


class VideoScriptDetail(BaseModel):
    brief_id: str
    expanded_beats: List[VideoBeatExpanded] = Field(description="3-4 detailed beats covering 0-15 seconds")
    direction: str = Field(description="Cinematography and performance direction for Omni Flash (camera moves, lighting, pacing)")


class VideoBatchScripts(BaseModel):
    scripts: List[VideoScriptDetail]


# ---------------------------------------------------------------------------
# Helper: Build Omni Flash Prompt
# ---------------------------------------------------------------------------
def build_omni_prompt(
    brand_name: str,
    product_name: str,
    featured_products: List[Dict[str, Any]],
    casting_description: str,
    brand_kit: Dict[str, Any],
    beats: List[Dict[str, Any]],
    voiceover: str,
    direction: str,
    language: str = "en",
    has_uploaded_images: bool = True,
    duration_s: int = VIDEO_DURATION_S,
) -> str:
    """Produces the exact Omni Flash 1.2 prompt with <IMAGE_REF_i> bindings."""
    prod_label = " and ".join(p["name"] for p in featured_products) if featured_products else product_name
    lines = [
        f"{duration_s}-second vertical 9:16 Meta Reels ad for {prod_label} by {brand_name}. Photoreal, shot on high-end camera, natural physical motion.",
    ]

    if featured_products:
        lines.append(
            "PRODUCT LOCK: Every product on screen is one of these real products, reproduced exactly as in its "
            "reference image (same packaging silhouette, typography, surface finishes, colors, and pump/cap). "
            "Never invent variants or swap with generic containers."
        )
        for i, p in enumerate(featured_products):
            lock_desc = sanitize_video_prompt(p.get("lock") or p.get("name") or "")
            lines.append(f"- <IMAGE_REF_{i}> is {lock_desc}")
    elif has_uploaded_images:
        lines.append(
            f"PRODUCT LOCK: Reference images show the real {product_name}. Reproduce it exactly with the same shape, "
            "materials and label artwork."
        )

    if casting_description:
        lines.append(f"CASTING: {casting_description}")

    if brand_kit:
        mood = brand_kit.get("visual_mood", "")
        primary_hex = brand_kit.get("primary_hex", "")
        accent_hex = brand_kit.get("accent_hex", "")
        bg_hex = brand_kit.get("background_hex", "")

        primary_name = hex_to_color_name(primary_hex) if primary_hex else ""
        accent_name = hex_to_color_name(accent_hex) if accent_hex else ""
        bg_name = hex_to_color_name(bg_hex) if bg_hex else ""

        palette_names = [c for c in dict.fromkeys([primary_name, accent_name, bg_name]) if c]
        if len(palette_names) > 1:
            palette_desc = ", ".join(palette_names[:-1]) + " and " + palette_names[-1]
        elif palette_names:
            palette_desc = palette_names[0]
        else:
            palette_desc = "brand accent tones"

        lines.append(
            f"BRAND LOOK: {mood}; color accents in brand palette {palette_desc} (props, wardrobe, set), "
            "never overpowering the product."
        )

    lines.append("TIMELINE:")
    for b in beats or []:
        on_screen = sanitize_video_prompt(b.get("on_screen_text") or "")
        text = f' On-screen text: "{on_screen}".' if on_screen else ""
        vis = sanitize_video_prompt(b.get("visual") or "")
        lines.append(f"- {b.get('time')}: {vis}{text} Audio: {b.get('audio')}")

    if voiceover:
        spoken = f"spoken in {language}, " if language and language.lower() not in ("english", "en") else ""
        lines.append(f'VOICEOVER ({spoken}natural conversational tone, matches timeline): "{voiceover}"')

    if direction:
        lines.append(f"DIRECTION: {sanitize_video_prompt(direction)}")
    lines.append(NO_END_SCREEN_LINE)

    lines.append(
        "DEVICE ORIENTATION & SCREEN INTEGRITY: Every laptop, smartphone, tablet, and computer monitor must appear strictly upright in its natural, physically correct orientation. Laptops sit flat on desks with keyboards at the bottom and screens upright. Phones are held vertically upright with front cameras at the top. All UI, dashboards, software screens, and text must be horizontal and right-side up, NEVER inverted, upside-down, or mirrored."
    )
    lines.append(
        "AVOID: hex color codes, raw hex codes, color hashes, raw hex values, color code labels, printed hex strings, "
        "inverted laptop screens, upside-down laptops, backward laptops, laptops held upside-down or flipped, "
        "inverted phones, upside-down phone screens, mirrored screens, reverse UI, backwards display, "
        "floating distorted keyboards, impossible hinge angles, backward screens, celebrity likeness, "
        "famous actors or public figures, glamorous airbrushed influencer aesthetic, competitor logos, "
        "hallucinated pack text, illegible on-screen text, distorted hands, extra fingers, generic 3D renders, "
        + NO_END_SCREEN_AVOID + "."
    )
    return sanitize_video_prompt("\n".join(lines))


# ---------------------------------------------------------------------------
_SLOP_BUZZWORDS_RE = re.compile(
    r"\b(masterpiece|8k|ultra-detailed|hyper-realistic|trending on artstation|award-winning|epic|mind-blowing|stunning)\b",
    re.IGNORECASE,
)

CLEANLINESS_GUARDRAIL = (
    "Clean editorial composition, crisp legible typography, generous negative space, "
    "natural textures, no clutter, no watermarks, no extra random text."
)


def _strip_ai_slop(text: str) -> str:
    cleaned = _SLOP_BUZZWORDS_RE.sub("", text or "")
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,.;")
    if CLEANLINESS_GUARDRAIL.lower() not in cleaned.lower():
        cleaned = f"{cleaned}. {CLEANLINESS_GUARDRAIL}" if cleaned else CLEANLINESS_GUARDRAIL
    return cleaned


def _industry_typography_rule(category: str, business_type: str) -> str:
    c = f"{category} {business_type}".lower()
    if any(w in c for w in ("luxury", "beauty", "skincare", "cosmetic", "jewelry", "real estate", "home", "interior")):
        return "High-contrast editorial serif headline with one italic emphasis word + tracked-out uppercase sans-serif micro-label (max 2 fonts)."
    if any(w in c for w in ("fintech", "finance", "saas", "tech", "software", "health", "medical", "legal")):
        return "Clean, tight-tracked geometric sans-serif, bold weight, with one keyword highlighted in the brand accent color (max 2 fonts)."
    if any(w in c for w in ("food", "beverage", "drink", "coffee", "tea", "snack")):
        return "Expressive custom display or playful condensed lettering on a warm, saturated backdrop (max 2 fonts)."
    if any(w in c for w in ("fitness", "sport", "gaming", "event", "apparel", "fashion")):
        return "Tall, condensed all-caps or stacked background display type behind a 3D foreground hero (max 2 fonts)."
    return "Clean, tight-tracked geometric sans-serif or editorial serif headline (max 2 fonts, no CTA button)."


# [A6] Static Prompt Writer (Senior Art Director & Creative Prompt Architect)
# ---------------------------------------------------------------------------
class StaticPromptWriter:
    """Senior Art Director Agent: writes simple, editorial, agency-grade 6-part prompts."""

    def __init__(self, client: genai.Client):
        self.client = client

    async def write_batch(
        self,
        briefs: List[StaticBrief],
        brand_profile: Dict[str, Any],
        references: Dict[str, Any],
        style_tokens: Optional[Dict[str, Any]] = None,
        default_aspect: str = "4:5",
        preset_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Processes a batch of up to 5 static briefs using the Senior Art Director Prompt Architect."""
        if not briefs:
            return []

        products = brand_profile.get("products", [])
        brand_name = brand_profile.get("brand_name", "")
        category = brand_profile.get("product_category", "")
        business_type = brand_profile.get("business_type", "physical_product")
        brand_kit = brand_profile.get("brand_kit", {})
        logo = brand_profile.get("logo", {})
        has_product_ref = bool(products) and business_type == "physical_product"
        typo_rule = _industry_typography_rule(category, business_type)

        brief_summaries = []
        for b in briefs:
            prod_name = products[b.product_index]["name"] if 0 <= b.product_index < len(products) else brand_profile.get("product_name", "")
            brief_summaries.append(
                f"[{b.id}] Persona: {b.persona} | Hobby Hook: {getattr(b, 'hobby_hook', '') or b.angle} | Meta Signal: {getattr(b, 'meta_signal', '') or b.framework}\n"
                f"  Framework: {b.framework} | Angle: {b.angle} | Product: {prod_name}\n"
                f"  Headline (verbatim, in quotes): \"{short_headline(b.copy.image_headline)}\"\n"
                f"  Creative Context: {b.scene_direction}"
            )

        palette_str = (
            f"Primary {brand_kit.get('primary_hex')}, Accent {brand_kit.get('accent_hex')}, "
            f"Background {brand_kit.get('background_hex')}, Text {brand_kit.get('text_hex')}"
            if brand_kit else (brand_profile.get("color_palette") or "2-3 intentional brand tones + neutral black/white/cream")
        )

        instructions = (
            f"# Role: Senior Art Director & Creative Prompt Architect for {brand_name} ({category})\n"
            "Write simple, easy-to-execute, editorial image-generation prompts—never generic AI slop.\n\n"
            "## 1. Anti-AI-Slop Rules (STRICTLY FORBIDDEN)\n"
            "- Never use empty buzzwords: 'masterpiece', '8k', 'ultra-detailed', 'hyper-realistic', 'trending on artstation', 'award-winning', 'epic', 'mind-blowing', 'stunning'.\n"
            "- Never use plastic/airbrushed skin, glowing neon holograms, floating random particles/sparkles, rainbow gradients, cheesy starburst discount stickers, or busy collages.\n"
            "- Protect 35-50% clean negative space on every canvas—using NATURAL, CONTINUOUS scene space (calm out-of-focus background, clean studio backdrop, open table expanse, or soft shadow falloff). NEVER create boxy solid-color split panels, hard-cut rectangular sidebars, or pasted-on top/bottom color bars.\n"
            "- Never use heavy drop-shadows, 3D bevels, thick outlines, or loud gradient boxes behind text. Use bare editorial text.\n"
            "- Never use proper personal names; describe any person as photogenic, well-groomed, with age, styling, and clear, smooth, healthy blemish-free skin (no pimples, acne, or blemishes).\n\n"
            "## 2. Conceptualisation Protocol (Full-Bleed & Cohesive)\n"
            "Create a single, full-bleed, edge-to-edge photographic or studio composition (NO split-screen color blocks or boxed text panels). "
            "For each brief, pick ONE strong concept (Object Substitution / Metaphor, Macro Micro-Interaction, Ingredient-as-Environment, Visceral Sensory Close-Up, or Z-Axis Depth Layering) "
            "and pair it with ONE tension (Quiet negative space vs. bold hero object, Obsidian dark mode vs. one razor-sharp accent color, or Warm organic texture vs. crisp geometric precision).\n\n"
            "## 3. Typography, Logo Placement & Contrast Discipline\n"
            f"- Typography voice for this industry: {typo_rule}\n"
            f"- Brand Palette (lock to max 2-3 intentional colors + neutral black/white/cream): {palette_str}\n"
            "- LOGO IN TOP-RIGHT CORNER (MANDATORY): Always place the brand logo/wordmark small, crisp, and high-contrast in the TOP-RIGHT CORNER (6-8% inset from top and right edges). Never place it on the left or center, and never invent extra icons.\n"
            "- Keep Headline (2-5 words) verbatim in quotes. Never alter the copy. Place the headline naturally in the clean negative space of the scene (not inside a solid-color bar).\n"
            "- NO IN-IMAGE CTA (CRITICAL): Do NOT render any CTA button, pill, badge, or 'Shop Now'/'Apply Now'/'Learn More' text inside the image.\n"
            "- HIGH TEXT CONTRAST (CRITICAL): Place the headline ONLY on clean negative space with strong luminance contrast—crisp light/white text on deep dark tones (or a subtle feathered dark gradient scrim), or deep dark/charcoal text on clean light/cream surfaces. Never place text over busy textures or low-contrast mid-tones.\n"
            "- Specify physical lighting ('soft diffused editorial studio key light', 'crisp rim lighting', 'warm golden-hour side light') and physical materials ('matte-anodized aluminum', 'frosted glass', 'heavyweight cotton paper grain', 'clear smooth healthy skin').\n\n"
            "## 4. Required 6-Part Output Structure for `final_prompt`\n"
            "1. Format & Framing (full-bleed edge-to-edge camera angle + composition; NO split-screen panels or bars)\n"
            "2. Concept & Subject (single focal hero object/person + tactile material details)\n"
            "3. Environment & Negative Space (continuous full-bleed backdrop, surface texture, where the 35-50% natural breathing room sits)\n"
            "4. Lighting & Color Palette (2-3 exact colors, light direction, shadow quality)\n"
            "5. Typography, Logo & Verbatim Text (small high-contrast brand logo/wordmark pinned to TOP-RIGHT corner; headline font style, weight, placement on high-contrast negative space, verbatim quoted Headline ONLY — no CTA button)\n"
            f"6. Cleanliness Guardrail: End with \"{CLEANLINESS_GUARDRAIL}\"\n\n"
            "BRIEFS:\n" + "\n\n".join(brief_summaries)
        )

        try:
            response = await asyncio.to_thread(
                self.client.models.generate_content,
                model=TEXT_MODEL,
                contents=instructions,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=StaticBatchArtDirection,
                    temperature=0.75,
                ),
            )
            data = json.loads(response.text)
            art_map = {item["brief_id"]: item for item in data.get("scenes", [])}
        except Exception as e:
            logger.warning(f"[A6/Writer] Art Director prompt call failed, using fallback: {e}")
            art_map = {}

        results: List[Dict[str, Any]] = []
        for idx, brief in enumerate(briefs, start=1):
            art = art_map.get(brief.id, {})
            forbidden_names = [brief.persona, (brand_profile.get("bullseye_target") or {}).get("persona_name", "")]

            prod = products[brief.product_index] if 0 <= brief.product_index < len(products) else None
            prod_name = prod["name"] if prod else (brand_profile.get("product_name") or "")
            prod_lock = prod["lock"] if prod else (brand_profile.get("product_visual_description") or "")
            prod_img_idx = prod["index"] if prod else 0

            headline_clean = short_headline(brief.copy.image_headline)
            cta_clean = short_headline(brief.copy.cta, MAX_CTA_WORDS) or "Shop Now"
            meta_headline_clean = brief.copy.meta_headline or headline_clean

            raw_prompt = (art.get("final_prompt") or "").strip()
            if not raw_prompt:
                raw_prompt = (
                    f"Full-bleed continuous hero composition for {brand_name}'s {prod_name} (no split-screen color bars or side panels). "
                    f"{brief.scene_direction}. Generous 40% natural continuous negative space. "
                    f"Soft diffused editorial studio key light, palette {palette_str}. "
                    f"Logo: small high-contrast \"{brand_name}\" wordmark/logo pinned in the TOP-RIGHT CORNER (6-8% margin). "
                    f"Typography: {typo_rule} High-contrast Headline \"{headline_clean}\" on clean negative space (no CTA button or pill)."
                )
            core_prompt = _strip_ai_slop(sanitize_visual_prompt(raw_prompt, forbidden_names))

            ref_anchors = []
            if has_product_ref and prod_lock:
                ref_anchors.append(
                    f"IMAGE 1 = PRODUCT-REF ({prod_name} by {brand_name}): reproduce exact shape, colors, materials, and label text: {prod_lock[:600]}"
                )
            if logo.get("path"):
                logo_num = 2 if (has_product_ref and prod_lock) else 1
                ref_anchors.append(
                    f"IMAGE {logo_num} = BRAND LOGO: place ONLY this exact authentic {brand_name} logo small, crisp, and high-contrast in the TOP-RIGHT CORNER (6-8% inset from top and right edges). Do NOT redraw, invent extra icons, or move it elsewhere."
                )
            else:
                ref_anchors.append(
                    f"BRAND WORDMARK: place \"{brand_name}\" small, crisp, and high-contrast ONLY in the TOP-RIGHT CORNER (6-8% inset from top and right edges). Never invent extra icons."
                )
            anchor_prefix = ("\n".join(ref_anchors) + "\n\n") if ref_anchors else ""

            aspect_prompts = {
                asp: f"Format: {asp} commercial ad creative.\n{anchor_prefix}{core_prompt}"
                for asp in ("1:1", "4:5", "9:16")
            }

            blueprint = {
                "creative_id": brief.id,
                "framework_key": brief.framework,
                "framework_name": brief.angle,
                "template_id": "editorial_art_director",
                "headline": meta_headline_clean,
                "image_headline": headline_clean,
                "cta": cta_clean,
                "primary_text": brief.copy.primary_text,
                "visual_prompt": core_prompt,
                "art_director_prompt": aspect_prompts.get(default_aspect, aspect_prompts["4:5"]),
                "concept_type": art.get("concept_type") or "Editorial Hero",
                "tension": art.get("tension") or "Quiet negative space vs. bold hero object",
                "callout_points": [],
                "comparison_theirs": "",
                "target_audience_resonance": brief.angle,
            }

            results.append({
                "id": brief.id,
                "brief_id": brief.id,
                "persona": brief.persona,
                "hobby_hook": getattr(brief, "hobby_hook", ""),
                "meta_signal": getattr(brief, "meta_signal", ""),
                "angle_name": brief.angle,
                "stage": brief.stage,
                "framework": brief.framework,
                "concept_source": brief.concept_source,
                "product_name": prod_name,
                "product_lock": prod_lock,
                "product_image_index": prod_img_idx,
                "proof_ids": brief.proof_ids,
                "template_name": art.get("concept_type") or "Art Director Concept",
                "reference": None,
                "blueprint": blueprint,
                "copy": {
                    "image_headline": headline_clean,
                    "cta": cta_clean,
                    "meta_headline": meta_headline_clean,
                    "primary_text": brief.copy.primary_text,
                },
                "prompt_preview": aspect_prompts.get(default_aspect, aspect_prompts["4:5"]),
                "prompts_by_aspect": aspect_prompts,
                "checks": {
                    "proof_ids": brief.proof_ids,
                    "unknown_proof_ids": [],
                    "avoid_words": [],
                },
            })

        return results

    async def rewrite_static(
        self,
        brief: StaticBrief,
        current_ad: Dict[str, Any],
        critic_notes: str,
        brand_profile: Dict[str, Any],
        references: Dict[str, Any],
        aspect: str = "4:5",
    ) -> Dict[str, Any]:
        """Rewrites a single static ad that failed critic check using the Senior Art Director rubric."""
        prompt = (
            "You are the Senior Art Director & Creative Prompt Architect fixing an image prompt that failed QA.\n"
            f"Current Prompt: {current_ad.get('blueprint', {}).get('visual_prompt')}\n"
            f"CRITIC'S REWRITE NOTE: {critic_notes}\n\n"
            "Rewrite the prompt following the 6-part structure (Full-bleed continuous Format & Framing with NO solid-color split bars or side panels, Concept & Subject, "
            "Natural Continuous Negative Space 35-50%, Lighting & Color Palette, Brand logo/wordmark pinned small in TOP-RIGHT corner + Headline with high-contrast legibility and NO CTA button/pill, Cleanliness Guardrail). "
            "No AI-slop buzzwords. Return only the updated prompt."
        )

        try:
            resp = await asyncio.to_thread(
                self.client.models.generate_content,
                model=TEXT_MODEL,
                contents=prompt,
            )
            new_core = _strip_ai_slop(resp.text.strip())
        except Exception as e:
            logger.warning(f"[A6/Writer] Rewrite call failed: {e}")
            new_core = _strip_ai_slop(current_ad.get("blueprint", {}).get("visual_prompt", "") + " " + critic_notes)

        updated = dict(current_ad)
        updated["blueprint"]["visual_prompt"] = new_core
        updated["blueprint"]["art_director_prompt"] = f"Format: {aspect} commercial ad creative.\n{new_core}"

        aspect_prompts = {
            asp: f"Format: {asp} commercial ad creative.\n{new_core}"
            for asp in ("1:1", "4:5", "9:16")
        }
        updated["prompts_by_aspect"] = aspect_prompts
        updated["prompt_preview"] = aspect_prompts.get(aspect, aspect_prompts["4:5"])
        return updated


# ---------------------------------------------------------------------------
# [A7] Video Script Writer
# ---------------------------------------------------------------------------
class VideoScriptWriter:
    """Takes VideoBriefs from A5, expands into beat scripts, and builds Omni Flash prompts."""

    def __init__(self, client: genai.Client):
        self.client = client

    async def write_batch(
        self,
        briefs: List[VideoBrief],
        brand_profile: Dict[str, Any],
        references: Dict[str, Any],
        style_tokens: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Processes a batch of up to 5 video briefs in one model call."""
        if not briefs:
            return []

        products = brand_profile.get("products", [])
        brand_name = brand_profile.get("brand_name", "")
        brand_kit = brand_profile.get("brand_kit", {})
        bs = brand_profile.get("bullseye_target", {})
        casting = bs.get("casting_description", "")
        markets = brand_profile.get("markets", [])
        lang = markets[0].get("language", "en") if markets and isinstance(markets, list) else "en"

        brief_summaries = []
        for b in briefs:
            featured = [products[p]["name"] for p in b.product_indexes if 0 <= p < len(products)]
            brief_summaries.append(
                f"[{b.id}] Persona: {b.persona} | Hobby Hook: {getattr(b, 'hobby_hook', '') or b.angle} | Meta Signal: {getattr(b, 'meta_signal', '') or b.format}\n"
                f"  Format: {b.format} | Angle: {b.angle} | Products: {', '.join(featured) or 'Hero Product'}\n"
                f"  Hook Line (verbatim): \"{b.copy.hook_line}\"\n"
                f"  Voiceover (verbatim): \"{b.copy.voiceover}\"\n"
                f"  Input Beats: {'; '.join(f'{beat.time}: {beat.visual}' for beat in b.beats)}"
            )

        instructions = (
            f"You are the Commercial Video Director for {brand_name}.\n"
            "For each 15-second vertical video brief below, expand the beats into a full cinematography production script.\n"
            "THE HOOK LINE AND VOICEOVER ARE FINAL AND MUST BE USED VERBATIM.\n\n"
            f"CASTING: {casting}\n"
            f"BRIEFS TO EXPAND:\n" + "\n\n".join(brief_summaries) + "\n\n"
            "Format: 3-4 beats covering 0-15 seconds (e.g. 0-3s, 3-8s, 8-12s, 12-15s). Provide detailed visual action and camera motion.\n"
            "NO END SCREEN (CRITICAL): the final beat stays inside the live scene (product in use or a natural hero moment). Never write an end screen, end card, logo slate, title card, CTA card or button, packshot on a plain background, or a fade to a brand-colour screen.\n"
            "NO HEX CODES (CRITICAL): Never use hex color codes (e.g. #FF5252, #FFFFFF) or raw color codes in expanded visual beats, direction, or on-screen text. Always use natural descriptive color words (e.g. 'vibrant coral red', 'warm cream', 'dark navy').\n"
            "DEVICE & SCREEN RULES (CRITICAL): All laptops, desktop monitors, tablets, and smartphones must remain strictly upright in normal gravity. Laptop keyboards sit flat on desk surfaces, screens hinge from the base right-side up. NEVER describe laptops being flipped, turned backward, rotated upside-down, or held awkwardly in mid-air. To show software or screens, describe clean over-the-shoulder views, direct desktop screencasts, or talent looking directly at the upright display. All on-screen UI, dashboards, and app interfaces must be oriented right-side up, never inverted or mirrored.\n"
            "CRITICAL: Never include proper character names (e.g. 'Ananya', 'Sarah') in expanded visual beats or direction. Always use "
            "anonymous physical descriptions ('A young commuter', 'A 25-year-old woman in casual office wear'). "
            "Avoid celebrity likeness, famous actors, or glamorous model tropes."
        )

        try:
            response = await asyncio.to_thread(
                self.client.models.generate_content,
                model=TEXT_MODEL,
                contents=instructions,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=VideoBatchScripts,
                    temperature=0.7,
                ),
            )
            data = json.loads(response.text)
            scripts_map = {item["brief_id"]: item for item in data.get("scripts", [])}
        except Exception as e:
            logger.warning(f"[A7/Writer] Video script batch failed, using brief beats: {e}")
            scripts_map = {}

        results: List[Dict[str, Any]] = []
        for brief in briefs:
            script_detail = scripts_map.get(brief.id, {})
            expanded_beats_data = script_detail.get("expanded_beats", [])

            if expanded_beats_data:
                beats = [b if isinstance(b, dict) else b.model_dump() for b in expanded_beats_data]
            else:
                beats = [b.model_dump() for b in brief.beats]

            direction = script_detail.get("direction", f"{brief.format.upper()} video ad with natural phone/cinema camera motion.")

            forbidden_names = [brief.persona, (brand_profile.get("bullseye_target") or {}).get("persona_name", "")]
            for b in beats:
                if isinstance(b, dict):
                    if "visual" in b:
                        cleaned_vis = sanitize_visual_prompt(b["visual"], forbidden_names)
                        cleaned_vis = sanitize_device_actions(cleaned_vis)
                        b["visual"] = sanitize_video_prompt(cleaned_vis)
                    if "on_screen_text" in b:
                        b["on_screen_text"] = sanitize_video_prompt(b["on_screen_text"])
            direction = sanitize_video_prompt(sanitize_device_actions(sanitize_visual_prompt(direction, forbidden_names)))

            # Featured products
            featured = [products[p] for p in brief.product_indexes if 0 <= p < len(products)]
            ref_image_indexes = [p["index"] for p in featured]

            # Video reference if any
            vref_match = None
            vid_refs = references.get("video", {})
            if brief.hook_mechanic_from:
                m = re.search(r"\bV0*(\d+)\b", str(brief.hook_mechanic_from), re.IGNORECASE)
                if m:
                    v_key = f"V{int(m.group(1))}"
                    vref_match = vid_refs.get(v_key)
                if not vref_match:
                    clean_src = str(brief.hook_mechanic_from).strip("[] ").upper()
                    vref_match = vid_refs.get(clean_src)

            # Fallback: if video references exist in vid_refs, pair with an available competitor video ref
            if not vref_match and vid_refs:
                vid_list = list(vid_refs.values())
                vref_match = vid_list[(briefs.index(brief)) % len(vid_list)]

            omni_prompt_text = build_omni_prompt(
                brand_name=brand_name,
                product_name=brand_profile.get("product_name", ""),
                featured_products=featured,
                casting_description=casting,
                brand_kit=brand_kit,
                beats=beats,
                voiceover=brief.copy.voiceover,
                direction=direction,
                language=lang,
                has_uploaded_images=bool(products),
                duration_s=VIDEO_DURATION_S,
            )

            results.append({
                "id": brief.id,
                "brief_id": brief.id,
                "persona": brief.persona,
                "hobby_hook": getattr(brief, "hobby_hook", ""),
                "meta_signal": getattr(brief, "meta_signal", ""),
                "angle_name": brief.angle,
                "stage": brief.stage,
                "format": brief.format,
                "hook_line": brief.copy.hook_line,
                "voiceover": brief.copy.voiceover,
                "product_names": [p["name"] for p in featured],
                "ref_image_indexes": ref_image_indexes,
                "proof_ids": brief.proof_ids,
                "duration_s": VIDEO_DURATION_S,
                "aspect_ratio": "9:16",
                "resolution": "720p",
                "beats": beats,
                "direction": direction,
                "omni_prompt": omni_prompt_text,
                "reference": {"competitor": vref_match["competitor"], "hook": vref_match["hook"]} if vref_match else None,
                "checks": {
                    "proof_ids": brief.proof_ids,
                    "unknown_proof_ids": [],
                    "avoid_words": [],
                },
            })

        return results

    async def rewrite_video(
        self,
        brief: VideoBrief,
        current_ad: Dict[str, Any],
        critic_notes: str,
        brand_profile: Dict[str, Any],
        references: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Rewrites a single video ad that failed critic check based on critic notes."""
        prompt = (
            f"You are the Commercial Video Director revising a 15s video ad.\n"
            f"Ad ID: {current_ad.get('id')}\n"
            f"Voiceover: \"{current_ad.get('voiceover')}\"\n"
            f"Current Direction: {current_ad.get('direction')}\n"
            f"CRITIC'S REWRITE NOTE: {critic_notes}\n\n"
            "Revise the timeline beats and direction to resolve the critic's concerns.\n"
            "DEVICE RULE: Ensure all laptops, phones, and screens are strictly upright, flat on desk, right-side up, never inverted or backward.\n"
            "NO END SCREEN: the final beat stays in the live scene; never an end screen, end card, logo slate, CTA card or fade to a brand-colour screen.\n"
            "Ensure the hook is visually arresting, pacing fits 15 seconds, and product interaction is realistic."
        )

        try:
            resp = await asyncio.to_thread(
                self.client.models.generate_content,
                model=TEXT_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=VideoScriptDetail,
                ),
            )
            data = json.loads(resp.text)
            beats = data.get("expanded_beats", current_ad.get("beats", []))
            direction = data.get("direction", current_ad.get("direction", ""))
        except Exception as e:
            logger.warning(f"[A7/Writer] Video rewrite call failed: {e}")
            beats = current_ad.get("beats", [])
            direction = current_ad.get("direction", "") + " " + critic_notes

        forbidden_names = [brief.persona, (brand_profile.get("bullseye_target") or {}).get("persona_name", "")]
        for b in beats:
            if isinstance(b, dict):
                if "visual" in b:
                    cleaned_vis = sanitize_visual_prompt(b["visual"], forbidden_names)
                    cleaned_vis = sanitize_device_actions(cleaned_vis)
                    b["visual"] = sanitize_video_prompt(cleaned_vis)
                if "on_screen_text" in b:
                    b["on_screen_text"] = sanitize_video_prompt(b["on_screen_text"])
        direction = sanitize_video_prompt(sanitize_device_actions(sanitize_visual_prompt(direction, forbidden_names)))

        updated = dict(current_ad)
        updated["beats"] = beats
        updated["direction"] = direction

        # Rebuild omni prompt
        products = brand_profile.get("products", [])
        featured = [products[p] for p in brief.product_indexes if 0 <= p < len(products)]
        brand_name = brand_profile.get("brand_name", "")
        brand_kit = brand_profile.get("brand_kit", {})
        casting = (brand_profile.get("bullseye_target") or {}).get("casting_description", "")
        markets = brand_profile.get("markets", [])
        lang = markets[0].get("language", "en") if markets and isinstance(markets, list) else "en"

        updated["omni_prompt"] = build_omni_prompt(
            brand_name=brand_name,
            product_name=brand_profile.get("product_name", ""),
            featured_products=featured,
            casting_description=casting,
            brand_kit=brand_kit,
            beats=beats,
            voiceover=current_ad.get("voiceover", ""),
            direction=direction,
            language=lang,
            has_uploaded_images=bool(products),
            duration_s=VIDEO_DURATION_S,
        )
        return updated
