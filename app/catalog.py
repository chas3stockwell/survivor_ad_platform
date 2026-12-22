"""Survivor episode timelines and simulated DSP bidder profiles."""

from __future__ import annotations

from app.models import Beat, BidderProfile, Creative, EpisodeDetail, EpisodeSummary

PHASE_LABELS = {
    "cold_open": "Cold Open",
    "camp_life": "Camp Life & Alliances",
    "reward_challenge": "Reward Challenge",
    "idol_hunt": "Idol Hunt / Advantage Play",
    "immunity_challenge": "Immunity Challenge",
    "pre_tribal": "Pre-Tribal Scramble",
    "tribal_council": "Tribal Council",
    "vote_reveal": "Vote Reveal / Torch Snuff",
}


def _beat(
    beat_id: str,
    start: int,
    duration: int,
    phase: str,
    title: str,
    tension: float,
    churn: float,
    attention: float,
    cliffhanger: str,
    tags: list[str],
    *,
    protected: bool = False,
    lockout_reason: str | None = None,
    candidate: bool = False,
    brand_safety: str = "standard",
) -> Beat:
    return Beat(
        beat_id=beat_id,
        start_sec=start,
        end_sec=start + duration,
        phase=phase,
        phase_label=PHASE_LABELS[phase],
        title=title,
        narrative_tension=tension,
        viewer_churn_risk=churn,
        attention_index=attention,
        cliffhanger_type=cliffhanger,
        scene_context_tags=tags,
        protected_moment=protected,
        lockout_reason=lockout_reason,
        break_candidate=candidate,
        brand_safety_tier=brand_safety,
    )


def _assemble(raw: list[tuple], scale: float = 1.0) -> list[Beat]:
    beats: list[Beat] = []
    t = 0
    for i, row in enumerate(raw, start=1):
        (
            duration,
            phase,
            title,
            tension,
            churn,
            attention,
            cliff,
            tags,
            flags,
        ) = row
        duration = max(20, int(round(duration * scale)))
        protected = "P" in flags
        candidate = "C" in flags
        reason = None
        if protected:
            reason = flags.split(":", 1)[1] if ":" in flags else "Protected moment"
        beats.append(
            _beat(
                f"b{i:02d}",
                t,
                duration,
                phase,
                title,
                tension,
                churn,
                attention,
                cliff,
                tags,
                protected=protected,
                lockout_reason=reason,
                candidate=candidate,
                brand_safety="standard",
            )
        )
        t += duration
    return beats


# Each row: duration, phase, title, tension, churn, attention, cliffhanger, tags, flags
# Flags: C = SCTE-35 candidate cue at beat end, P:reason = protected lockout

EPISODE_1_BEATS = _assemble(
    [
        (40, "cold_open", "Previously on Survivor", 0.42, 0.38, 0.55, "recap", ["recap", "narration"], ""),
        (50, "cold_open", "Boats approach the island", 0.58, 0.22, 0.78, "arrival", ["ocean", "arrival"], ""),
        (45, "cold_open", "Marooning jump into open water", 0.81, 0.12, 0.93, "physical_shock", ["marooning", "water"], "P:Marooning climax"),
        (35, "cold_open", "Castaways hit the beach", 0.64, 0.18, 0.86, "none", ["beach", "arrival"], "C"),
        (55, "camp_life", "Tribe names and first impressions", 0.38, 0.34, 0.62, "none", ["camp", "social"], ""),
        (50, "camp_life", "Shelter scramble in the rain", 0.47, 0.29, 0.68, "none", ["camp", "weather"], ""),
        (45, "camp_life", "Early alliance whispers", 0.55, 0.24, 0.74, "alliance_seed", ["strategy", "whisper"], "C"),
        (60, "camp_life", "Fire-making failure at dusk", 0.51, 0.27, 0.70, "none", ["camp", "fire"], ""),
        (40, "camp_life", "Confessional: trust no one", 0.49, 0.31, 0.66, "none", ["confessional"], "C"),
        (35, "reward_challenge", "Reward challenge briefing", 0.52, 0.26, 0.73, "none", ["challenge", "host"], ""),
        (70, "reward_challenge", "Balance beam and puzzle race", 0.74, 0.14, 0.90, "challenge_build", ["challenge", "endurance"], ""),
        (40, "reward_challenge", "Photo-finish reward win", 0.88, 0.08, 0.96, "photo_finish", ["challenge", "win"], "P:Challenge photo finish"),
        (30, "reward_challenge", "Winners celebrate, losers walk", 0.57, 0.21, 0.80, "none", ["challenge", "aftermath"], "C"),
        (50, "camp_life", "Reward feast vs. hungry camp", 0.44, 0.30, 0.67, "none", ["camp", "food"], ""),
        (55, "idol_hunt", "First clue around camp", 0.62, 0.20, 0.81, "clue", ["idol", "clue"], ""),
        (50, "idol_hunt", "Night search in the jungle", 0.71, 0.16, 0.87, "search", ["idol", "night"], ""),
        (40, "idol_hunt", "Idol found — keep or share?", 0.84, 0.10, 0.94, "idol_reveal", ["idol", "secret"], "P:Idol play climax"),
        (35, "idol_hunt", "Idol holder returns to camp", 0.66, 0.19, 0.83, "none", ["idol", "camp"], "C"),
        (40, "immunity_challenge", "Immunity challenge stakes explained", 0.60, 0.18, 0.82, "none", ["challenge", "immunity"], ""),
        (80, "immunity_challenge", "Endurance hold over water", 0.79, 0.11, 0.92, "challenge_build", ["challenge", "endurance"], ""),
        (45, "immunity_challenge", "Immunity necklace photo finish", 0.93, 0.06, 0.98, "photo_finish", ["challenge", "immunity"], "P:Challenge photo finish"),
        (30, "immunity_challenge", "Safe tribe, vulnerable tribe", 0.68, 0.17, 0.85, "none", ["immunity", "aftermath"], "C"),
        (50, "pre_tribal", "Losing tribe fractures", 0.73, 0.15, 0.86, "alliance_fracture", ["strategy", "camp"], ""),
        (55, "pre_tribal", "Vote split contingency talks", 0.80, 0.13, 0.89, "vote_math", ["strategy", "whisper"], ""),
        (45, "pre_tribal", "Target campaigns at the well", 0.77, 0.14, 0.88, "alliance_fracture", ["strategy", "paranoia"], "C"),
        (40, "pre_tribal", "Walking to Tribal Council", 0.82, 0.12, 0.90, "processional", ["tribal", "night"], ""),
        (50, "tribal_council", "Jeff opens Tribal Council", 0.70, 0.16, 0.87, "none", ["tribal", "host"], ""),
        (70, "tribal_council", "Alliance cracks under questioning", 0.85, 0.09, 0.94, "interrogation", ["tribal", "strategy"], ""),
        (40, "tribal_council", "Castaways cast votes", 0.90, 0.07, 0.96, "voting", ["tribal", "vote"], "P:Vote casting"),
        (55, "vote_reveal", "Jeff reads the votes", 0.97, 0.04, 0.99, "vote_reveal", ["vote", "reveal"], "P:Vote reveal"),
        (40, "vote_reveal", "Torch snuffed — first boot", 0.94, 0.05, 0.98, "torch_snuff", ["torch", "elimination"], "P:Torch snuff"),
        (35, "vote_reveal", "Final words and next-time-on", 0.61, 0.28, 0.72, "next_episode", ["credits", "tease"], "C"),
    ],
    scale=1.68,
)

EPISODE_7_BEATS = _assemble(
    [
        (35, "cold_open", "Previously: tribes collide", 0.48, 0.33, 0.60, "recap", ["recap"], ""),
        (45, "cold_open", "Merge feast on the new beach", 0.57, 0.20, 0.82, "merge", ["merge", "feast"], ""),
        (40, "cold_open", "Buffs dropped — one tribe remains", 0.72, 0.14, 0.90, "merge", ["merge", "reveal"], "P:Merge reveal"),
        (30, "cold_open", "New camp, old grudges", 0.63, 0.19, 0.84, "none", ["camp", "merge"], "C"),
        (50, "camp_life", "Majority math after the merge", 0.58, 0.25, 0.76, "vote_math", ["strategy", "camp"], ""),
        (55, "camp_life", "Cross-tribe alliance pitch", 0.66, 0.21, 0.80, "alliance_seed", ["strategy", "whisper"], "C"),
        (45, "camp_life", "Paranoia over missing canteens", 0.61, 0.23, 0.77, "none", ["camp", "paranoia"], ""),
        (40, "reward_challenge", "Loved-ones reward tease", 0.64, 0.18, 0.83, "emotional", ["reward", "family"], ""),
        (75, "reward_challenge", "Obstacle course for letters", 0.76, 0.13, 0.91, "challenge_build", ["challenge", "reward"], ""),
        (40, "reward_challenge", "Reward photo finish", 0.89, 0.08, 0.96, "photo_finish", ["challenge", "win"], "P:Challenge photo finish"),
        (30, "reward_challenge", "Letters from home", 0.70, 0.16, 0.88, "emotional", ["reward", "family"], "C"),
        (45, "idol_hunt", "Beware advantage washes ashore", 0.74, 0.15, 0.89, "clue", ["idol", "advantage"], ""),
        (50, "idol_hunt", "Two players hunt the same idol", 0.83, 0.11, 0.93, "search", ["idol", "race"], ""),
        (40, "idol_hunt", "Double idol finds collide", 0.91, 0.07, 0.97, "idol_reveal", ["idol", "secret"], "P:Idol play climax"),
        (35, "idol_hunt", "Idol holders hide their tells", 0.78, 0.14, 0.90, "none", ["idol", "camp"], "C"),
        (40, "immunity_challenge", "Individual immunity begins", 0.69, 0.16, 0.86, "none", ["challenge", "immunity"], ""),
        (85, "immunity_challenge", "Balance and memory gauntlet", 0.84, 0.10, 0.94, "challenge_build", ["challenge", "endurance"], ""),
        (40, "immunity_challenge", "Immunity necklace photo finish", 0.95, 0.05, 0.99, "photo_finish", ["challenge", "immunity"], "P:Challenge photo finish"),
        (30, "immunity_challenge", "Safe player, open season", 0.73, 0.15, 0.88, "none", ["immunity", "aftermath"], "C"),
        (50, "pre_tribal", "Vote targets multiply", 0.81, 0.12, 0.91, "vote_math", ["strategy", "paranoia"], ""),
        (55, "pre_tribal", "Idol bluff at the water well", 0.86, 0.10, 0.93, "idol_bluff", ["strategy", "idol"], ""),
        (45, "pre_tribal", "Split-vote vs. flush plan", 0.84, 0.11, 0.92, "alliance_fracture", ["strategy", "whisper"], "C"),
        (40, "pre_tribal", "Torches lit, walk to Tribal", 0.85, 0.10, 0.93, "processional", ["tribal", "night"], ""),
        (55, "tribal_council", "Jury seats watch the merge tribe", 0.74, 0.14, 0.89, "none", ["tribal", "jury"], ""),
        (70, "tribal_council", "Live vote scrambling at Tribal", 0.90, 0.08, 0.96, "interrogation", ["tribal", "strategy"], ""),
        (35, "tribal_council", "Advantage whispered to Jeff", 0.93, 0.06, 0.98, "idol_play", ["tribal", "idol"], "P:Idol play climax"),
        (50, "vote_reveal", "Votes read — idol nullifies", 0.98, 0.03, 0.99, "vote_reveal", ["vote", "idol"], "P:Vote reveal"),
        (40, "vote_reveal", "Second vote and torch snuff", 0.96, 0.04, 0.98, "torch_snuff", ["torch", "elimination"], "P:Torch snuff"),
        (30, "vote_reveal", "Next time on Survivor", 0.58, 0.30, 0.70, "next_episode", ["credits", "tease"], "C"),
    ],
    scale=1.91,
)

EPISODE_13_BEATS = _assemble(
    [
        (35, "cold_open", "Previously: final four remain", 0.55, 0.28, 0.68, "recap", ["recap", "finale"], ""),
        (40, "cold_open", "Dawn of the finale", 0.62, 0.18, 0.84, "finale", ["finale", "camp"], ""),
        (35, "cold_open", "Final immunity looms", 0.74, 0.12, 0.91, "stakes", ["finale", "immunity"], "P:Finale stakes open"),
        (30, "cold_open", "Last morning at camp", 0.60, 0.20, 0.82, "none", ["camp", "finale"], "C"),
        (50, "camp_life", "Final four breakfast deals", 0.67, 0.19, 0.83, "alliance_seed", ["strategy", "finale"], ""),
        (45, "camp_life", "Jury management confessionals", 0.63, 0.22, 0.80, "none", ["confessional", "jury"], "C"),
        (40, "reward_challenge", "Final reward: letters from home", 0.66, 0.17, 0.85, "emotional", ["reward", "family"], ""),
        (35, "reward_challenge", "Loved ones leave the beach", 0.58, 0.21, 0.80, "none", ["reward", "family"], "C"),
        (40, "idol_hunt", "Last advantage hidden at camp", 0.73, 0.14, 0.88, "clue", ["idol", "advantage"], ""),
        (30, "idol_hunt", "Advantage pocketed before immunity", 0.70, 0.16, 0.86, "none", ["idol", "finale"], "C"),
        (40, "immunity_challenge", "Final immunity challenge briefing", 0.72, 0.14, 0.88, "none", ["challenge", "finale"], ""),
        (90, "immunity_challenge", "Tower of endurance and puzzle", 0.86, 0.09, 0.95, "challenge_build", ["challenge", "endurance"], ""),
        (45, "immunity_challenge", "Final immunity photo finish", 0.96, 0.04, 0.99, "photo_finish", ["challenge", "immunity"], "P:Challenge photo finish"),
        (30, "immunity_challenge", "Winner is safe — three remain", 0.78, 0.12, 0.91, "none", ["immunity", "aftermath"], "C"),
        (50, "pre_tribal", "Fire-making vs. vote debate", 0.84, 0.10, 0.93, "vote_math", ["strategy", "fire"], ""),
        (45, "pre_tribal", "Last pitches before Tribal", 0.82, 0.11, 0.92, "alliance_fracture", ["strategy", "finale"], "C"),
        (55, "tribal_council", "Jury files into Tribal", 0.80, 0.10, 0.93, "none", ["tribal", "jury"], ""),
        (60, "tribal_council", "Final four plead their cases", 0.88, 0.08, 0.96, "interrogation", ["tribal", "finale"], ""),
        (40, "tribal_council", "Immunity winner chooses fire", 0.92, 0.06, 0.97, "fire_choice", ["tribal", "fire"], "P:Fire-making choice"),
        (70, "vote_reveal", "Fire-making challenge climax", 0.97, 0.03, 0.99, "fire_making", ["fire", "finale"], "P:Fire-making climax"),
        (40, "vote_reveal", "Final Tribal Council opening", 0.85, 0.09, 0.94, "ftc", ["tribal", "jury"], "C"),
        (80, "tribal_council", "Jury questions the finalists", 0.89, 0.08, 0.95, "interrogation", ["tribal", "jury"], ""),
        (45, "tribal_council", "Jury votes in the urn", 0.93, 0.05, 0.98, "voting", ["vote", "jury"], "P:Vote casting"),
        (50, "vote_reveal", "Winner reveal — votes read live", 0.99, 0.02, 1.00, "winner_reveal", ["vote", "winner"], "P:Winner reveal"),
        (35, "vote_reveal", "Sole Survivor celebration", 0.80, 0.14, 0.90, "celebration", ["finale", "winner"], ""),
        (30, "vote_reveal", "Reunion tease and credits", 0.52, 0.34, 0.64, "credits", ["credits"], "C"),
    ],
    scale=2.42,
)


def _episode(
    episode_id: str,
    title: str,
    season_episode: str,
    logline: str,
    beats: list[Beat],
) -> EpisodeDetail:
    phases = []
    for beat in beats:
        if beat.phase_label not in phases:
            phases.append(beat.phase_label)
    return EpisodeDetail(
        episode_id=episode_id,
        title=title,
        season_episode=season_episode,
        duration_sec=beats[-1].end_sec,
        logline=logline,
        phases=phases,
        beats=beats,
        protected_moments=[
            {
                "beat_id": b.beat_id,
                "start_sec": b.start_sec,
                "end_sec": b.end_sec,
                "title": b.title,
                "reason": b.lockout_reason,
            }
            for b in beats
            if b.protected_moment
        ],
        candidate_cues=[
            {
                "beat_id": b.beat_id,
                "timestamp_sec": b.end_sec,
                "title": b.title,
                "phase": b.phase,
            }
            for b in beats
            if b.break_candidate
        ],
    )


EPISODES: dict[str, EpisodeDetail] = {
    "ep1-marooning": _episode(
        "ep1-marooning",
        "Marooning & First Tribal",
        "S48E01",
        "Eighteen strangers hit the beach, hunt the first idol, and send someone home.",
        EPISODE_1_BEATS,
    ),
    "ep7-merge": _episode(
        "ep7-merge",
        "Merge Double-Idol Scramble",
        "S48E07",
        "The merge feast turns into a double-idol race before a chaotic Tribal Council.",
        EPISODE_7_BEATS,
    ),
    "ep13-finale": _episode(
        "ep13-finale",
        "Finale & Fire-Making",
        "S48E13",
        "Final immunity, fire-making, and a live winner reveal close the season.",
        EPISODE_13_BEATS,
    ),
}


def list_episodes() -> list[EpisodeSummary]:
    return [
        EpisodeSummary(
            episode_id=ep.episode_id,
            title=ep.title,
            season_episode=ep.season_episode,
            duration_sec=ep.duration_sec,
            logline=ep.logline,
            phases=ep.phases,
        )
        for ep in EPISODES.values()
    ]


def get_episode(episode_id: str) -> EpisodeDetail:
    if episode_id not in EPISODES:
        raise KeyError(episode_id)
    return EPISODES[episode_id]


def _creative(cid: str, duration: int, name: str) -> Creative:
    return Creative(creative_id=cid, duration_sec=duration, name=name)  # type: ignore[arg-type]


BIDDERS: list[BidderProfile] = [
    BidderProfile(
        bidder_id="trailforge",
        name="TrailForge Outdoor",
        dsp="SummitBid",
        category="outdoor",
        brand="TrailForge",
        creatives=[
            _creative("tf-30", 30, "Ridge Pack 30"),
            _creative("tf-60", 60, "Into the Wild 60"),
        ],
        base_cpm=18.5,
        daily_budget_usd=168000,
        freq_cap_per_episode=3,
        phase_weights={
            "cold_open": 1.15,
            "camp_life": 1.05,
            "reward_challenge": 1.25,
            "idol_hunt": 1.35,
            "immunity_challenge": 1.30,
            "pre_tribal": 0.95,
            "tribal_council": 0.80,
            "vote_reveal": 0.70,
        },
        tension_affinity=0.35,
        duration_weights={"15": 0.7, "30": 1.1, "60": 1.25},
        tag_affinities={"challenge": 0.2, "idol": 0.25, "ocean": 0.15, "camp": 0.1},
        pacing_curve="evening",
    ),
    BidderProfile(
        bidder_id="summitpack",
        name="Summit Pack Co",
        dsp="RidgeX",
        category="outdoor",
        brand="Summit Pack",
        creatives=[
            _creative("sp-15", 15, "Daypack sting"),
            _creative("sp-30", 30, "Summit ready"),
        ],
        base_cpm=14.0,
        daily_budget_usd=104000,
        freq_cap_per_episode=4,
        phase_weights={
            "cold_open": 1.05,
            "camp_life": 1.10,
            "reward_challenge": 1.20,
            "idol_hunt": 1.22,
            "immunity_challenge": 1.18,
            "pre_tribal": 0.90,
            "tribal_council": 0.75,
            "vote_reveal": 0.65,
        },
        tension_affinity=0.2,
        duration_weights={"15": 1.05, "30": 1.1, "60": 0.8},
        tag_affinities={"challenge": 0.15, "camp": 0.12},
        pacing_curve="even",
    ),
    BidderProfile(
        bidder_id="crunchisle",
        name="CrunchIsle Snacks",
        dsp="PantryDSP",
        category="snacks",
        brand="CrunchIsle",
        creatives=[_creative("ci-15", 15, "CrunchIsle 15")],
        base_cpm=9.5,
        daily_budget_usd=204000,
        freq_cap_per_episode=6,
        phase_weights={
            "cold_open": 0.85,
            "camp_life": 1.35,
            "reward_challenge": 1.05,
            "idol_hunt": 0.90,
            "immunity_challenge": 0.95,
            "pre_tribal": 1.00,
            "tribal_council": 0.80,
            "vote_reveal": 0.70,
        },
        tension_affinity=-0.15,
        duration_weights={"15": 1.3, "30": 0.7, "60": 0.4},
        tag_affinities={"camp": 0.25, "food": 0.3, "feast": 0.2},
        pacing_curve="even",
    ),
    BidderProfile(
        bidder_id="islandfuel",
        name="IslandFuel Bars",
        dsp="PantryDSP",
        category="snacks",
        brand="IslandFuel",
        creatives=[
            _creative("if-15", 15, "Fuel the tribe"),
            _creative("if-30", 30, "IslandFuel 30"),
        ],
        base_cpm=11.0,
        daily_budget_usd=132000,
        freq_cap_per_episode=5,
        phase_weights={
            "cold_open": 0.90,
            "camp_life": 1.28,
            "reward_challenge": 1.15,
            "idol_hunt": 1.00,
            "immunity_challenge": 1.12,
            "pre_tribal": 0.95,
            "tribal_council": 0.78,
            "vote_reveal": 0.68,
        },
        tension_affinity=-0.05,
        duration_weights={"15": 1.2, "30": 1.0, "60": 0.5},
        tag_affinities={"challenge": 0.18, "food": 0.22, "camp": 0.15},
        pacing_curve="afternoon",
    ),
    BidderProfile(
        bidder_id="apexmotors",
        name="Apex Motors",
        dsp="DriveSide",
        category="auto",
        brand="Apex",
        creatives=[
            _creative("ax-30", 30, "Apex night drive"),
            _creative("ax-60", 60, "Apex brand film"),
        ],
        base_cpm=24.0,
        daily_budget_usd=312000,
        freq_cap_per_episode=2,
        phase_weights={
            "cold_open": 1.10,
            "camp_life": 0.85,
            "reward_challenge": 1.05,
            "idol_hunt": 1.00,
            "immunity_challenge": 1.15,
            "pre_tribal": 1.40,
            "tribal_council": 1.25,
            "vote_reveal": 0.90,
        },
        tension_affinity=0.55,
        duration_weights={"15": 0.5, "30": 1.05, "60": 1.35},
        tag_affinities={"strategy": 0.2, "tribal": 0.18, "night": 0.15},
        pacing_curve="evening",
    ),
    BidderProfile(
        bidder_id="horizonev",
        name="Horizon EV",
        dsp="DriveSide",
        category="auto",
        brand="Horizon",
        creatives=[_creative("hz-30", 30, "Horizon silent torque")],
        base_cpm=21.0,
        daily_budget_usd=216000,
        freq_cap_per_episode=2,
        phase_weights={
            "cold_open": 1.05,
            "camp_life": 0.88,
            "reward_challenge": 1.00,
            "idol_hunt": 0.95,
            "immunity_challenge": 1.10,
            "pre_tribal": 1.32,
            "tribal_council": 1.18,
            "vote_reveal": 0.85,
        },
        tension_affinity=0.4,
        duration_weights={"15": 0.55, "30": 1.2, "60": 0.9},
        tag_affinities={"finale": 0.2, "strategy": 0.12},
        pacing_curve="evening",
    ),
    BidderProfile(
        bidder_id="wanderlust",
        name="Wanderlust Travel",
        dsp="VoyageBid",
        category="travel",
        brand="Wanderlust",
        creatives=[
            _creative("wl-30", 30, "Island weekender"),
            _creative("wl-60", 60, "Wanderlust odyssey"),
        ],
        base_cpm=17.5,
        daily_budget_usd=156000,
        freq_cap_per_episode=3,
        phase_weights={
            "cold_open": 1.30,
            "camp_life": 1.05,
            "reward_challenge": 1.10,
            "idol_hunt": 1.08,
            "immunity_challenge": 1.00,
            "pre_tribal": 0.95,
            "tribal_council": 0.85,
            "vote_reveal": 0.75,
        },
        tension_affinity=0.15,
        duration_weights={"15": 0.7, "30": 1.1, "60": 1.2},
        tag_affinities={"ocean": 0.28, "arrival": 0.22, "beach": 0.2, "reward": 0.12},
        pacing_curve="even",
    ),
    BidderProfile(
        bidder_id="streamnest",
        name="StreamNest",
        dsp="NestX",
        category="streaming",
        brand="StreamNest",
        creatives=[
            _creative("sn-15", 15, "Next episode sting"),
            _creative("sn-30", 30, "StreamNest originals"),
        ],
        base_cpm=13.5,
        daily_budget_usd=244000,
        freq_cap_per_episode=4,
        phase_weights={
            "cold_open": 1.20,
            "camp_life": 1.00,
            "reward_challenge": 0.95,
            "idol_hunt": 1.05,
            "immunity_challenge": 1.00,
            "pre_tribal": 1.10,
            "tribal_council": 1.15,
            "vote_reveal": 1.25,
        },
        tension_affinity=0.25,
        duration_weights={"15": 1.15, "30": 1.1, "60": 0.7},
        tag_affinities={"tease": 0.3, "credits": 0.25, "finale": 0.2},
        pacing_curve="evening",
    ),
    BidderProfile(
        bidder_id="shieldlife",
        name="ShieldLife Insurance",
        dsp="HarborBid",
        category="insurance",
        brand="ShieldLife",
        creatives=[_creative("sl-30", 30, "ShieldLife 30")],
        base_cpm=19.0,
        daily_budget_usd=188000,
        freq_cap_per_episode=2,
        phase_weights={
            "cold_open": 0.95,
            "camp_life": 1.05,
            "reward_challenge": 0.90,
            "idol_hunt": 0.92,
            "immunity_challenge": 1.00,
            "pre_tribal": 1.20,
            "tribal_council": 1.22,
            "vote_reveal": 0.80,
        },
        tension_affinity=0.3,
        duration_weights={"15": 0.6, "30": 1.25, "60": 0.85},
        tag_affinities={"strategy": 0.1, "tribal": 0.12},
        min_brand_safety="standard",
        pacing_curve="even",
    ),
    BidderProfile(
        bidder_id="tidebet",
        name="TideBet Sportsbook",
        dsp="WagerNet",
        category="sportsbook",
        brand="TideBet",
        creatives=[
            _creative("tb-15", 15, "Live odds sting"),
            _creative("tb-30", 30, "TideBet challenge"),
        ],
        base_cpm=22.0,
        daily_budget_usd=276000,
        freq_cap_per_episode=3,
        phase_weights={
            "cold_open": 0.90,
            "camp_life": 0.80,
            "reward_challenge": 1.45,
            "idol_hunt": 1.05,
            "immunity_challenge": 1.50,
            "pre_tribal": 1.10,
            "tribal_council": 0.70,
            "vote_reveal": 0.40,
        },
        tension_affinity=0.5,
        duration_weights={"15": 1.2, "30": 1.15, "60": 0.6},
        tag_affinities={"challenge": 0.35, "immunity": 0.25},
        excluded_phases=["vote_reveal"],
        min_brand_safety="standard",
        pacing_curve="evening",
    ),
    BidderProfile(
        bidder_id="harborlager",
        name="Harbor Lager",
        dsp="PourHouse",
        category="beverage",
        brand="Harbor Lager",
        creatives=[
            _creative("hl-15", 15, "Harbor cold open"),
            _creative("hl-30", 30, "Harbor sunset"),
        ],
        base_cpm=12.5,
        daily_budget_usd=144000,
        freq_cap_per_episode=4,
        phase_weights={
            "cold_open": 1.00,
            "camp_life": 1.22,
            "reward_challenge": 1.18,
            "idol_hunt": 0.95,
            "immunity_challenge": 1.08,
            "pre_tribal": 1.05,
            "tribal_council": 0.90,
            "vote_reveal": 0.72,
        },
        tension_affinity=0.05,
        duration_weights={"15": 1.2, "30": 1.05, "60": 0.55},
        tag_affinities={"feast": 0.25, "reward": 0.18, "camp": 0.12},
        excluded_phases=["vote_reveal"],
        pacing_curve="evening",
    ),
    BidderProfile(
        bidder_id="pulsewear",
        name="PulseWear",
        dsp="ArenaDSP",
        category="apparel",
        brand="PulseWear",
        creatives=[
            _creative("pw-15", 15, "PulseWear sprint"),
            _creative("pw-30", 30, "PulseWear kit"),
        ],
        base_cpm=15.0,
        daily_budget_usd=124000,
        freq_cap_per_episode=4,
        phase_weights={
            "cold_open": 1.08,
            "camp_life": 0.95,
            "reward_challenge": 1.32,
            "idol_hunt": 1.05,
            "immunity_challenge": 1.35,
            "pre_tribal": 0.90,
            "tribal_council": 0.78,
            "vote_reveal": 0.70,
        },
        tension_affinity=0.28,
        duration_weights={"15": 1.15, "30": 1.1, "60": 0.65},
        tag_affinities={"challenge": 0.28, "endurance": 0.2},
        pacing_curve="afternoon",
    ),
    BidderProfile(
        bidder_id="campfirecoffee",
        name="Campfire Coffee",
        dsp="PantryDSP",
        category="beverage",
        brand="Campfire Coffee",
        creatives=[_creative("cc-15", 15, "Campfire pour")],
        base_cpm=8.8,
        daily_budget_usd=96000,
        freq_cap_per_episode=5,
        phase_weights={
            "cold_open": 0.95,
            "camp_life": 1.40,
            "reward_challenge": 0.90,
            "idol_hunt": 1.00,
            "immunity_challenge": 0.88,
            "pre_tribal": 1.05,
            "tribal_council": 0.85,
            "vote_reveal": 0.70,
        },
        tension_affinity=-0.1,
        duration_weights={"15": 1.35, "30": 0.6, "60": 0.3},
        tag_affinities={"camp": 0.3, "fire": 0.22, "food": 0.1},
        pacing_curve="even",
    ),
    BidderProfile(
        bidder_id="northline",
        name="Northline Telecom",
        dsp="SignalBid",
        category="telecom",
        brand="Northline",
        creatives=[
            _creative("nl-30", 30, "Northline coverage"),
            _creative("nl-60", 60, "Northline story"),
        ],
        base_cpm=16.5,
        daily_budget_usd=180000,
        freq_cap_per_episode=3,
        phase_weights={
            "cold_open": 1.00,
            "camp_life": 1.08,
            "reward_challenge": 0.95,
            "idol_hunt": 1.00,
            "immunity_challenge": 0.98,
            "pre_tribal": 1.18,
            "tribal_council": 1.12,
            "vote_reveal": 0.88,
        },
        tension_affinity=0.18,
        duration_weights={"15": 0.65, "30": 1.15, "60": 1.1},
        tag_affinities={"strategy": 0.1, "finale": 0.15},
        pacing_curve="even",
    ),
]


def list_bidders() -> list[BidderProfile]:
    return list(BIDDERS)
