#!/usr/bin/env python3
import os
import sys
import math
import json
import argparse
import urllib.request
import urllib.error
import random
import colorsys
from PIL import Image, ImageDraw, ImageFont

def parse_args():
    parser = argparse.ArgumentParser(description="GitHub Repo Galaxy GIF Generator")
    parser.add_argument("--username", default="arghya-dev-007", help="GitHub username")
    parser.add_argument("--theme", default="deep-space", help="Galaxy theme")
    parser.add_argument("--width", type=int, default=1200, help="GIF width")
    parser.add_argument("--height", type=int, default=520, help="GIF height")
    parser.add_argument("--fps", type=int, default=16, help="Frames per second")
    parser.add_argument("--duration", type=int, default=6, help="Duration in seconds")
    parser.add_argument("--output", default="dist/repo-galaxy.gif", help="Output GIF path")
    parser.add_argument("--data-file", default="", help="Optional JSON file with repository data")
    return parser.parse_args()

LANGUAGE_PALETTE = {
    "HTML": "#e44d26",
    "JavaScript": "#f7df1e",
    "TypeScript": "#3178c6",
    "Python": "#3572A5",
    "CSS": "#a855f7",
    "Java": "#ea580c",
    "C++": "#00599c",
    "C": "#555555",
    "C#": "#178600",
    "Rust": "#dea584",
    "Go": "#00add8",
    "PHP": "#4F5D95",
    "Ruby": "#701516",
    "Shell": "#89e051",
    "Kotlin": "#A97BFF",
    "Swift": "#F05138",
    "Dart": "#00B4AB",
    "Vue": "#41b883",
    "SQL": "#e38c00",
    "SCSS": "#c6538c",
    "Standard ML": "#dc566d",
    "Other": "#94a3b8",
}

STAR_COLORS = {
    "O_B": [(147, 197, 253), (96, 165, 250), (56, 189, 248), (191, 219, 254)],
    "A_F": [(255, 255, 255), (248, 250, 252), (226, 232, 240), (241, 245, 249)],
    "G_K": [(254, 240, 138), (253, 224, 71), (251, 191, 36), (245, 158, 11)],
    "M_NEBULA": [(233, 213, 255), (192, 132, 252), (168, 85, 247), (244, 114, 182)],
}

def get_language_color(name):
    if not name or name in ("Unknown", "Other"):
        return "#94a3b8"
    if name in LANGUAGE_PALETTE:
        return LANGUAGE_PALETTE[name]
    # Deterministic HSL to RGB fallback
    # Match the browser hash without Python's per-process string salt.
    h = 0
    for char in name:
        h = (h * 31 + ord(char)) & 0xffffffff
    h %= 360
    r, g, b = colorsys.hls_to_rgb(h / 360.0, 0.6, 0.75)
    return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"

def hex_to_rgb(hex_str):
    hex_str = hex_str.lstrip("#")
    if len(hex_str) == 3:
        hex_str = "".join([c*2 for c in hex_str])
    return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))

def load_repositories(username, data_file=""):
    if data_file:
        with open(data_file, encoding="utf-8-sig") as f:
            raw = json.load(f)
        return normalize_repos(raw["value"] if isinstance(raw, dict) else raw)

    token = os.environ.get("GITHUB_TOKEN")
    all_repos = []
    page = 1
    per_page = 100
    while True:
        url = f"https://api.github.com/users/{username}/repos?per_page={per_page}&page={page}&sort=created&direction=asc"
        req = urllib.request.Request(url, headers={"User-Agent": "GitHub-Repo-Galaxy-CLI"})
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.load(resp)
        if not isinstance(data, list):
            raise ValueError("Invalid GitHub repository response")
        all_repos.extend(data)
        if len(data) < per_page:
            break
        page += 1

    if len(all_repos) > 0:
        # Fetch languages for repos
        for r in all_repos:
            owner = (r.get("owner") or {}).get("login") or username
            name = r.get("name")
            lang_url = f"https://api.github.com/repos/{owner}/{name}/languages"
            lang_req = urllib.request.Request(lang_url, headers={"User-Agent": "GitHub-Repo-Galaxy-CLI"})
            if token:
                lang_req.add_header("Authorization", f"Bearer {token}")
            try:
                with urllib.request.urlopen(lang_req, timeout=8) as l_resp:
                    r["language_bytes"] = json.loads(l_resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code in (403, 429):
                    raise
                print(f"Languages unavailable for {name}: {exc}")
    return normalize_repos(all_repos)

def normalize_repos(raw_list):
    repos = []
    unique = {int(r["id"]): r for r in raw_list if not r.get("private")}
    for _, r in sorted(unique.items()):
        repos.append({
            "id": int(r.get("id", 0)),
            "name": str(r.get("name", "unnamed")),
            "language": r.get("language") or "Other",
            "language_bytes": r.get("language_bytes") or {},
            "stars": int(r.get("stargazers_count", 0)),
        })
    return repos

def compute_language_stats(repos):
    bytes_map = {}
    repo_cnt_map = {}
    total_bytes = 0
    total_repos = 0

    has_any_bytes = False
    for r in repos:
        lb = r.get("language_bytes")
        if lb and isinstance(lb, dict) and len(lb) > 0:
            has_any_bytes = True
            for lang, b in lb.items():
                if isinstance(b, (int, float)) and b > 0:
                    bytes_map[lang] = bytes_map.get(lang, 0) + b
                    repo_cnt_map[lang] = repo_cnt_map.get(lang, 0) + 1
                    total_bytes += b
        elif r.get("language"):
            l = r["language"]
            repo_cnt_map[l] = repo_cnt_map.get(l, 0) + 1
            total_repos += 1

    stats = []
    if has_any_bytes and total_bytes > 0:
        for lang, b in bytes_map.items():
            pct = (b / total_bytes) * 100.0
            if pct >= 99.95:
                pct_str = "100%"
            elif pct >= 1.0:
                pct_str = f"{round(pct)}%"
            elif pct >= 0.05:
                pct_str = f"{pct:.1f}%"
            else:
                pct_str = "< 0.1%"
            color = get_language_color(lang)
            stats.append({
                "name": lang,
                "color": color,
                "bytes": b,
                "count": repo_cnt_map.get(lang, 1),
                "percentage": pct,
                "percentage_display": pct_str
            })
        stats.sort(key=lambda s: (s["bytes"], s["count"]), reverse=True)
    else:
        for lang, cnt in repo_cnt_map.items():
            pct = (cnt / max(1, total_repos)) * 100.0
            pct_str = f"{round(pct)}%"
            color = get_language_color(lang)
            stats.append({
                "name": lang,
                "color": color,
                "bytes": 0,
                "count": cnt,
                "percentage": pct,
                "percentage_display": pct_str
            })
        stats.sort(key=lambda s: (s["percentage"], s["count"]), reverse=True)

    return stats

def get_font(size, bold=False):
    font_names = [
        "segoeuib.ttf" if bold else "segoeui.ttf",
        "arialbd.ttf" if bold else "arial.ttf",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf",
    ]
    font_dirs = ["C:/Windows/Fonts", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts"]
    for d in font_dirs:
        for fname in font_names:
            p = os.path.join(d, fname)
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    pass
    return ImageFont.load_default()

def hash_id(id_val, salt=0):
    val = (id_val ^ (salt * 0x9e3779b9)) & 0xFFFFFFFF
    val = ((val ^ (val >> 16)) * 0x85ebca6b) & 0xFFFFFFFF
    val = ((val ^ (val >> 13)) * 0xc2b2ae35) & 0xFFFFFFFF
    val = (val ^ (val >> 16)) & 0xFFFFFFFF
    return val / 4294967296.0

def main():
    args = parse_args()
    repos = load_repositories(args.username, args.data_file)
    total_repos = len(repos)
    total_stars = sum(r["stars"] for r in repos)
    lang_stats = compute_language_stats(repos)

    lang_str = ", ".join(f"{s['name']} {s['percentage_display']}" for s in lang_stats)
    print(f"Astronomical Galaxy Profile: @{args.username}")
    print(f"Repositories  : {total_repos}")
    print(f"Total Stars   : {total_stars}")
    print(f"Languages     : {lang_str}")

    width = args.width
    height = args.height
    fps = args.fps
    total_frames = fps * args.duration
    cx = width * 0.63
    cy = height * 0.50
    tilt = 0.48

    # Harmonize loop frequency for seamless loop across total_frames
    base_omega = (math.pi * 2) / (total_frames * 1.5)

    # Repository Stars (Real GitHub Repositories)
    stars = []
    for i, r in enumerate(repos):
        lb = r.get("language_bytes") or {}
        if lb and len(lb) > 0:
            lang = max(lb.keys(), key=lambda k: lb[k])
        else:
            lang = r.get("language") or "Other"

        # Match GalaxyLayout.ts. New IDs append without shifting older stars.
        best = -1
        for attempt in range(32):
            angle = (i + attempt) * 2.39996323 + (hash_id(r["id"], 202) - .5) * .45
            distance = min(width * .28, height * .65) * (.34 + .66 * hash_id(r["id"], 101 + attempt))
            x = cx + math.cos(angle) * distance
            y = cy + math.sin(angle) * distance * tilt
            gap = min((math.hypot(x - prev["x"], y - prev["y"]) for prev in stars), default=9999)
            if gap > best:
                best, sx, sy = gap, x, y
            if best >= 130:
                break

        radius = min(28, 5.5 + 3.5 * math.log1p(r["stars"]))
        color_hex = get_language_color(lang)

        stars.append({
            "name": r["name"],
            "stars": r["stars"],
            "radius": radius,
            "color_rgb": hex_to_rgb(color_hex),
            "x": sx, "y": sy,
        })

    # Procedural Dense Astronomical Galaxy: 2,400+ decorative stars
    rng = random.Random(42791)
    particles = []
    num_arms = 4
    arm_offsets = [(a * math.pi * 2) / num_arms for a in range(num_arms)]

    # 1. Distant Background Stars (400 stars)
    for _ in range(400):
        orbit_r = rng.random() * (width * 0.52)
        orbit_a = rng.random() * math.pi * 2
        speed = 0.0004 + rng.random() * 0.0008
        radius = 0.5 + rng.random() * 0.7
        color = rng.choice(STAR_COLORS["A_F"] if rng.random() < 0.7 else STAR_COLORS["O_B"])
        base_alpha = 0.2 + rng.random() * 0.4
        twinkle = rng.random() * math.pi * 2
        particles.append({"r": orbit_r, "a": orbit_a, "spd": speed, "rad": radius, "col": color, "alpha": base_alpha, "tw": twinkle, "layer": 1})

    # 2. Central Bulge & Luminous Core Cluster (500 stars)
    for _ in range(500):
        t = rng.random() ** 2.2
        orbit_r = 6 + t * 90
        orbit_a = rng.random() * math.pi * 2
        speed = (0.0022 / math.sqrt(orbit_r + 15)) * 1.3
        radius = 0.6 + rng.random() * 1.3
        color = rng.choice(STAR_COLORS["G_K"] if rng.random() < 0.65 else STAR_COLORS["A_F"])
        base_alpha = 0.4 + rng.random() * 0.55
        twinkle = rng.random() * math.pi * 2
        particles.append({"r": orbit_r, "a": orbit_a, "spd": speed, "rad": radius, "col": color, "alpha": base_alpha, "tw": twinkle, "layer": 2})

    # 3. 4 Spiral Arms & Gas Dust (1,300 stars)
    for i in range(1300):
        arm_idx = i % num_arms
        base_arm = arm_offsets[arm_idx]
        dist_t = rng.random() ** 1.35
        orbit_r = 24 + dist_t * 250
        scatter = (rng.random() - 0.5) * (0.2 + (orbit_r / 250) * 0.35)
        twist = 1.45
        spiral_a = base_arm + twist * math.log(1 + orbit_r * 0.08) + scatter
        speed = (0.0016 / math.sqrt(orbit_r * 0.05 + 1.0)) * 0.95
        radius = 0.65 + rng.random() * 1.5

        roll = rng.random()
        if roll < 0.35:
            color = rng.choice(STAR_COLORS["O_B"])
        elif roll < 0.65:
            color = rng.choice(STAR_COLORS["A_F"])
        elif roll < 0.85:
            color = rng.choice(STAR_COLORS["G_K"])
        else:
            color = rng.choice(STAR_COLORS["M_NEBULA"])

        base_alpha = 0.25 + rng.random() * 0.65
        twinkle = rng.random() * math.pi * 2
        particles.append({"r": orbit_r, "a": spiral_a, "spd": speed, "rad": radius, "col": color, "alpha": base_alpha, "tw": twinkle, "layer": 3})

    # 4. Foreground Sparkling Stars (200 stars)
    for _ in range(200):
        orbit_r = 40 + rng.random() * 250
        orbit_a = rng.random() * math.pi * 2
        speed = 0.0008 + rng.random() * 0.001
        radius = 1.3 + rng.random() * 1.4
        color = rng.choice(STAR_COLORS["A_F"] if rng.random() < 0.5 else STAR_COLORS["O_B"])
        base_alpha = 0.6 + rng.random() * 0.4
        twinkle = rng.random() * math.pi * 2
        particles.append({"r": orbit_r, "a": orbit_a, "spd": speed, "rad": radius, "col": color, "alpha": base_alpha, "tw": twinkle, "layer": 5})

    print(f"Generated {len(particles)} astronomical procedural stars across 4 spiral arms.")

    # Shooting Star / Meteor Timeline (deterministic diagonal streaks within loop)
    # Meteor 1 active frames 18..34, Meteor 2 active frames 55..72
    meteors = [
        {"start_f": 16, "dur_f": 18, "x0": width * 0.78, "y0": height * 0.08, "dx": -260, "dy": 150, "col": (224, 242, 254)},
        {"start_f": 52, "dur_f": 18, "x0": width * 0.62, "y0": height * 0.12, "dx": -280, "dy": 160, "col": (254, 240, 138)},
    ]

    # Prepare fonts
    font_repo_galaxy = get_font(11, bold=True)
    font_username = get_font(26, bold=True)
    font_stats = get_font(14, bold=True)
    font_sub = get_font(12, bold=False)
    font_arms = get_font(11, bold=True)
    font_lang = get_font(13, bold=True)
    font_star_label = get_font(12, bold=True)

    frames = []
    print(f"Rendering {total_frames} frames of cinematic spiral galaxy at {width}x{height} @ {fps} FPS...")

    for f_idx in range(total_frames):
        im = Image.new("RGBA", (width, height), (6, 9, 19, 255))
        draw = ImageDraw.Draw(im)

        # 1. Outer rounded card border
        card_margin = 12
        card_r = 24
        draw.rounded_rectangle(
            (card_margin, card_margin, width - card_margin, height - card_margin),
            radius=card_r,
            fill=(9, 13, 26, 255),
            outline=(75, 90, 140, 110),
            width=2,
        )

        # 2. Interstellar Nebula Dust Clouds (purple and blue gas fields)
        nebula_layers = [
            (cx - 50, cy - 15, 230, (168, 85, 247), 28), # Violet H-alpha
            (cx + 60, cy + 18, 250, (56, 189, 248), 24), # Cyan starburst
        ]
        for nx, ny, n_rad, n_col, n_alpha in nebula_layers:
            for step in range(n_rad, 20, -25):
                cur_a = int(n_alpha * (1.0 - step / n_rad))
                draw.ellipse(
                    (nx - step, ny - step * tilt, nx + step, ny + step * tilt),
                    fill=(n_col[0], n_col[1], n_col[2], cur_a),
                )

        # 3. Luminous Galactic Core (Multi-layer warm gold & ice blue halo)
        for r_step in range(160, 12, -12):
            factor = 1.0 - (r_step / 160.0)
            core_a = int(60 * (factor ** 1.6))
            rx = r_step
            ry = r_step * tilt
            # Blend from warm gold inner to indigo outer
            cr = int(254 * factor + 99 * (1 - factor))
            cg = int(240 * factor + 102 * (1 - factor))
            cb = int(138 * factor + 241 * (1 - factor))
            draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(cr, cg, cb, core_a))

        # Core concentric elliptical rings
        for ring_r in [28, 55, 92, 135]:
            rx = ring_r
            ry = ring_r * tilt
            draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(191, 219, 254, 45), width=1)

        # Ultra-bright central nucleus
        draw.ellipse((cx - 14, cy - 7, cx + 14, cy + 7), fill=(255, 255, 255, 240))

        # 4. Thousands of Decorative Stars
        for p in particles:
            cur_a = p["a"] + p["spd"] * f_idx * 1.3
            px = cx + math.cos(cur_a) * p["r"]
            py = cy + math.sin(cur_a) * p["r"] * tilt

            # Harmonic twinkling for seamless looping
            tw_harmonic = round((p["tw"] * total_frames) / (math.pi * 2)) * (math.pi * 2 / total_frames)
            tw = math.sin((f_idx / total_frames) * math.pi * 4 + tw_harmonic) * 0.28
            alpha = max(0.08, min(1.0, p["alpha"] + tw))

            c = p["col"]
            pr = p["rad"]
            if pr <= 0.8:
                draw.point((px, py), fill=(c[0], c[1], c[2], int(alpha * 255)))
            else:
                draw.ellipse(
                    (px - pr, py - pr, px + pr, py + pr),
                    fill=(c[0], c[1], c[2], int(alpha * 255)),
                )

        # 5. Shooting Stars / Meteors
        for m in meteors:
            if m["start_f"] <= f_idx < m["start_f"] + m["dur_f"]:
                prog = (f_idx - m["start_f"]) / m["dur_f"]
                head_x = m["x0"] + m["dx"] * prog
                head_y = m["y0"] + m["dy"] * prog
                trail_len = 65.0
                dist = math.hypot(m["dx"], m["dy"]) or 1.0
                tail_x = head_x - (m["dx"] / dist) * trail_len
                tail_y = head_y - (m["dy"] / dist) * trail_len

                alpha = math.sin(prog * math.pi)
                c = m["col"]

                # Trail line
                draw.line([(tail_x, tail_y), (head_x, head_y)], fill=(c[0], c[1], c[2], int(alpha * 200)), width=2)
                # Bright glowing head
                draw.ellipse((head_x - 2, head_y - 2, head_x + 2, head_y + 2), fill=(255, 255, 255, int(alpha * 255)))

        # 6. Repository Stars (Real GitHub Repositories)
        for index, s in enumerate(stars):
            sx, sy = s["x"], s["y"]
            sr = s["radius"]
            c = s["color_rgb"]

            # Outer luminous halo
            glow_r = sr * 3.0
            draw.ellipse((sx - glow_r, sy - glow_r, sx + glow_r, sy + glow_r), fill=(c[0], c[1], c[2], 55))
            # Main star disk
            draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(c[0], c[1], c[2], 255))
            # Core bright pinpoint
            inner_r = max(1.5, sr * 0.45)
            draw.ellipse((sx - inner_r, sy - inner_r, sx + inner_r, sy + inner_r), fill=(255, 255, 255, 245))

            # Cycle one label so names never collide in the README.
            if index != f_idx * len(stars) // total_frames:
                continue
            label_text = f"{s['name']}  ({s['stars']} stars)"
            tw = font_star_label.getlength(label_text)
            tx = sx + sr + 9 if sx + sr + 9 + tw < width - 26 else sx - sr - 9 - tw
            tx = max(25, min(tx, width - tw - 25))
            ty = sy - 7
            for ox, oy in [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)]:
                draw.text((tx + ox, ty + oy), label_text, font=font_star_label, fill=(6, 9, 19, 240))
            draw.text((tx, ty), label_text, font=font_star_label, fill=(248, 250, 252, 255))

        # 7. Top-Left HUD
        hud_x = 44
        hud_y = 48
        draw.text((hud_x, hud_y), "REPO  GALAXY", font=font_repo_galaxy, fill=(129, 140, 248, 255))
        hud_y += 32
        draw.text((hud_x, hud_y), f"@{args.username}", font=font_username, fill=(255, 255, 255, 255))
        hud_y += 36
        draw.text((hud_x, hud_y), f"{total_stars} stars · {total_repos} repositories", font=font_stats, fill=(203, 213, 225, 255))
        hud_y += 24
        draw.text((hud_x, hud_y), "Each star is a repository, sized by its stars.", font=font_sub, fill=(100, 116, 139, 255))

        # 8. Bottom-Left ARMS HUD (Support all detected languages in multi-column layout)
        num_langs = len(lang_stats)
        is_two_col = num_langs > 5
        col_width = 135
        items_per_col = math.ceil(min(num_langs, 10) / 2) if is_two_col else min(num_langs, 6)
        row_height = 21
        total_hud_h = items_per_col * row_height + 28
        arms_y = height - total_hud_h - 18

        draw.text((hud_x, arms_y), "ARMS", font=font_arms, fill=(100, 116, 139, 255))
        arms_y += 20

        display_stats = lang_stats[:10]
        for idx, stat in enumerate(display_stats):
            col = idx // items_per_col if is_two_col else 0
            row = idx % items_per_col if is_two_col else idx
            lx = hud_x + col * col_width
            ly = arms_y + row * row_height

            c = hex_to_rgb(stat["color"])
            draw.ellipse((lx + 2, ly + 4, lx + 10, ly + 12), fill=(c[0], c[1], c[2], 255))

            d_name = stat["name"] if len(stat["name"]) <= 11 else stat["name"][:10] + "…"
            draw.text((lx + 16, ly), d_name, font=font_lang, fill=(241, 245, 249, 255))

            pct_display = stat.get("percentage_display", f"{stat['percentage']}%")
            px = lx + (96 if is_two_col else 128)
            draw.text((px, ly), pct_display, font=font_lang, fill=(148, 163, 184, 255))

        if len(lang_stats) > 10:
            more_txt = f"+{len(lang_stats) - 10} more"
            draw.text((hud_x + col_width, arms_y + (items_per_col - 1) * row_height + 18), more_txt, font=font_sub, fill=(100, 116, 139, 255))

        # Quantize to RGB palette for crisp, lightweight GIF
        rgb_im = Image.new("RGB", im.size, (6, 9, 19))
        rgb_im.paste(im, mask=im.split()[3])
        quantized = rgb_im.quantize(colors=128, method=Image.Quantize.MEDIANCUT)
        frames.append(quantized)

    out_dir = os.path.dirname(args.output)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    frame_duration_ms = int(1000 / fps)
    print(f"Saving astronomical GIF to {args.output} ({len(frames)} frames, {frame_duration_ms}ms/frame)...")
    frames[0].save(
        args.output,
        save_all=True,
        append_images=frames[1:],
        duration=frame_duration_ms,
        loop=0,
        optimize=True,
    )
    file_size_kb = os.path.getsize(args.output) / 1024
    print(f"SUCCESS: Generated {args.output} ({file_size_kb:.1f} KB)")

if __name__ == "__main__":
    main()
