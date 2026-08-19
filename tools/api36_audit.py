#!/usr/bin/env python3
"""
api36_audit.py - static audit of an Android project for Google Play's
API 36 (Android 16) target requirement.

Reports what will break BEFORE you bump targetSdk, so the migration is a
checklist instead of a guessing game.

Usage:
    python tools/api36_audit.py /path/to/android/project
    python tools/api36_audit.py . --json
    python tools/api36_audit.py . --fail-on high

Exit codes:
    0  no findings at or above --fail-on
    1  findings at or above --fail-on   (use this in CI)
    2  bad invocation / project not found

No third-party dependencies. Python 3.8+.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterable

SEVERITIES = ("high", "medium", "low", "info")
SEVERITY_RANK = {s: i for i, s in enumerate(SEVERITIES)}

# Minimum toolchain that can compile against API 36.
MIN_AGP = (8, 9, 0)
MIN_GRADLE = (8, 11, 0)

SKIP_DIRS = {
    ".git", ".gradle", ".idea", "build", "out", "node_modules",
    ".cxx", "captures", ".kotlin",
}


@dataclass
class Finding:
    severity: str
    code: str
    title: str
    detail: str
    file: str = ""
    line: int = 0
    fix: str = ""

    def location(self) -> str:
        if not self.file:
            return ""
        return f"{self.file}:{self.line}" if self.line else self.file


@dataclass
class Project:
    root: Path
    gradle_files: list[Path] = field(default_factory=list)
    manifests: list[Path] = field(default_factory=list)
    version_catalogs: list[Path] = field(default_factory=list)
    wrapper_props: list[Path] = field(default_factory=list)
    source_files: list[Path] = field(default_factory=list)
    native_libs: list[Path] = field(default_factory=list)
    native_build: list[Path] = field(default_factory=list)
    xml_files: list[Path] = field(default_factory=list)


def walk(root: Path) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            yield Path(dirpath) / name


def scan(root: Path) -> Project:
    p = Project(root=root)
    for path in walk(root):
        name = path.name
        suffix = path.suffix
        if name in ("build.gradle", "build.gradle.kts"):
            p.gradle_files.append(path)
        elif name == "AndroidManifest.xml":
            p.manifests.append(path)
        elif name.endswith(".versions.toml"):
            p.version_catalogs.append(path)
        elif name == "gradle-wrapper.properties":
            p.wrapper_props.append(path)
        elif suffix in (".kt", ".java"):
            p.source_files.append(path)
        elif suffix == ".so":
            p.native_libs.append(path)
        elif name in ("CMakeLists.txt", "Android.mk", "Application.mk"):
            p.native_build.append(path)
        elif suffix == ".xml":
            p.xml_files.append(path)
    return p


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def rel(root: Path, path: Path) -> str:
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def parse_version(raw: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", raw)[:3]
    return tuple(int(x) for x in parts) if parts else ()


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def check_sdk_levels(p: Project) -> list[Finding]:
    out: list[Finding] = []
    seen_target = False
    for path in p.gradle_files:
        text = read(path)
        f = rel(p.root, path)
        for m in re.finditer(r"targetSdk(?:Version)?\s*[=(\s]\s*[\"']?(\d+)", text):
            seen_target = True
            value = int(m.group(1))
            if value >= 36:
                out.append(Finding(
                    "info", "SDK_TARGET_OK",
                    f"targetSdk is already {value}",
                    "Nothing to bump here. The behaviour checks below still apply.",
                    f, line_of(text, m.start()),
                ))
            else:
                out.append(Finding(
                    "high", "SDK_TARGET_LOW",
                    f"targetSdk is {value}, Google Play requires 36",
                    "From 31 Aug 2026 new apps and updates must target Android 16 "
                    "(API 36). Existing listings need at least 35 to stay visible "
                    "to new users.",
                    f, line_of(text, m.start()),
                    "Set targetSdk = 36 and compileSdk = 36, then work through the "
                    "behaviour findings below.",
                ))
        for m in re.finditer(r"compileSdk(?:Version)?\s*[=(\s]\s*[\"']?(\d+)", text):
            value = int(m.group(1))
            if value < 36:
                out.append(Finding(
                    "high", "SDK_COMPILE_LOW",
                    f"compileSdk is {value}",
                    "You cannot target 36 without compiling against 36.",
                    f, line_of(text, m.start()),
                    "Set compileSdk = 36.",
                ))
        for m in re.finditer(r"minSdk(?:Version)?\s*[=(\s]\s*[\"']?(\d+)", text):
            value = int(m.group(1))
            if value < 23:
                out.append(Finding(
                    "low", "SDK_MIN_VERY_LOW",
                    f"minSdk is {value}",
                    "Very low minSdk widens the behaviour matrix you must test "
                    "after the bump, and often needs core library desugaring.",
                    f, line_of(text, m.start()),
                ))
    if not seen_target:
        out.append(Finding(
            "medium", "SDK_TARGET_MISSING",
            "No targetSdk declaration found",
            "Could not find targetSdk in any Gradle file. If this project uses a "
            "convention plugin or a version catalog alias, check it by hand.",
        ))
    return out


def check_toolchain(p: Project) -> list[Finding]:
    out: list[Finding] = []
    agp_found = False

    def note_agp(raw: str, f: str, ln: int) -> None:
        nonlocal agp_found
        agp_found = True
        v = parse_version(raw)
        if v and v < MIN_AGP:
            out.append(Finding(
                "high", "AGP_TOO_OLD",
                f"Android Gradle Plugin {raw} is too old for API 36",
                f"Compiling against 36 needs AGP "
                f"{'.'.join(map(str, MIN_AGP))} or newer.",
                f, ln,
                "Bump AGP, then Gradle, then re-run this audit. Expect Kotlin "
                "plugin and dependency bumps to follow.",
            ))

    for path in p.version_catalogs:
        text = read(path)
        f = rel(p.root, path)
        for m in re.finditer(
            r"(?:agp|android-gradle-plugin|androidGradlePlugin)\s*=\s*\"([\d.]+)\"",
            text, re.IGNORECASE,
        ):
            note_agp(m.group(1), f, line_of(text, m.start()))

    for path in p.gradle_files:
        text = read(path)
        f = rel(p.root, path)
        for m in re.finditer(
            r"com\.android\.tools\.build:gradle:([\d.]+)", text
        ):
            note_agp(m.group(1), f, line_of(text, m.start()))

    for path in p.wrapper_props:
        text = read(path)
        f = rel(p.root, path)
        m = re.search(r"gradle-([\d.]+)-(?:all|bin)\.zip", text)
        if m:
            v = parse_version(m.group(1))
            if v and v < MIN_GRADLE:
                out.append(Finding(
                    "high", "GRADLE_TOO_OLD",
                    f"Gradle wrapper {m.group(1)} is too old",
                    f"AGP for API 36 requires Gradle "
                    f"{'.'.join(map(str, MIN_GRADLE))} or newer.",
                    f, line_of(text, m.start()),
                    "./gradlew wrapper --gradle-version <newer>",
                ))

    if not agp_found:
        out.append(Finding(
            "low", "AGP_UNKNOWN",
            "Could not determine the AGP version",
            "Checked version catalogs and Gradle files. Verify by hand that AGP "
            f"is at least {'.'.join(map(str, MIN_AGP))}.",
        ))
    return out


FGS_TYPE_PERMISSIONS = {
    "camera": "FOREGROUND_SERVICE_CAMERA",
    "connectedDevice": "FOREGROUND_SERVICE_CONNECTED_DEVICE",
    "dataSync": "FOREGROUND_SERVICE_DATA_SYNC",
    "health": "FOREGROUND_SERVICE_HEALTH",
    "location": "FOREGROUND_SERVICE_LOCATION",
    "mediaPlayback": "FOREGROUND_SERVICE_MEDIA_PLAYBACK",
    "mediaProcessing": "FOREGROUND_SERVICE_MEDIA_PROCESSING",
    "mediaProjection": "FOREGROUND_SERVICE_MEDIA_PROJECTION",
    "microphone": "FOREGROUND_SERVICE_MICROPHONE",
    "phoneCall": "FOREGROUND_SERVICE_PHONE_CALL",
    "remoteMessaging": "FOREGROUND_SERVICE_REMOTE_MESSAGING",
    "shortService": None,
    "specialUse": "FOREGROUND_SERVICE_SPECIAL_USE",
    "systemExempted": "FOREGROUND_SERVICE_SYSTEM_EXEMPTED",
}

SERVICE_RE = re.compile(r"<service\b[^>]*?(?:/>|>)", re.DOTALL)


def check_manifests(p: Project) -> list[Finding]:
    out: list[Finding] = []
    for path in p.manifests:
        text = read(path)
        f = rel(p.root, path)

        declared_perms = set(
            re.findall(r"android\.permission\.(FOREGROUND_SERVICE\w*)", text)
        )

        for m in SERVICE_RE.finditer(text):
            tag = m.group(0)
            ln = line_of(text, m.start())
            name_m = re.search(r'android:name\s*=\s*"([^"]+)"', tag)
            svc = name_m.group(1) if name_m else "<unnamed service>"
            type_m = re.search(r'android:foregroundServiceType\s*=\s*"([^"]+)"', tag)
            if not type_m:
                out.append(Finding(
                    "high", "FGS_TYPE_MISSING",
                    f"Service without foregroundServiceType: {svc}",
                    "Since API 34 every foreground service needs a declared type. "
                    "Starting one without a matching type throws "
                    "MissingForegroundServiceTypeException at runtime, and Play "
                    "review asks for a justification for specialUse.",
                    f, ln,
                    'Add android:foregroundServiceType="..." plus the matching '
                    "FOREGROUND_SERVICE_* permission. If this service is not a "
                    "foreground service, ignore this finding.",
                ))
                continue
            for t in re.split(r"\|", type_m.group(1)):
                t = t.strip()
                needed = FGS_TYPE_PERMISSIONS.get(t)
                if needed and needed not in declared_perms:
                    out.append(Finding(
                        "high", "FGS_PERMISSION_MISSING",
                        f"{svc} declares type '{t}' without {needed}",
                        "The type and its permission must both be present or the "
                        "service cannot start.",
                        f, ln,
                        f'Add <uses-permission android:name="android.permission.'
                        f'{needed}" />',
                    ))
                if t == "specialUse":
                    out.append(Finding(
                        "medium", "FGS_SPECIAL_USE",
                        f"{svc} uses foregroundServiceType 'specialUse'",
                        "Play requires a written justification for specialUse and "
                        "rejects submissions that use it as a catch-all.",
                        f, ln,
                        "Add a PROPERTY_SPECIAL_USE_FGS_SUBTYPE <property> and be "
                        "ready to justify it in the Play Console.",
                    ))

        for tag_name in ("activity", "activity-alias", "service", "receiver",
                         "provider"):
            # Match the whole element, so we only inspect ITS OWN children.
            # A lookahead on the body prevents a later sibling's <intent-filter>
            # from being attributed to a self-closing component.
            pattern = re.compile(
                rf"<{tag_name}\b(?P<attrs>[^>]*?)"
                rf"(?:/>|>(?P<body>.*?)</{tag_name}\s*>)",
                re.DOTALL,
            )
            for m in pattern.finditer(text):
                attrs = m.group("attrs") or ""
                body = m.group("body") or ""
                if "android:exported" in attrs:
                    continue
                if "<intent-filter" not in body:
                    continue
                name_m = re.search(r'android:name\s*=\s*"([^"]+)"', attrs)
                who = name_m.group(1) if name_m else f"<unnamed {tag_name}>"
                out.append(Finding(
                    "high", "EXPORTED_MISSING",
                    f"{who}: <{tag_name}> has an intent filter "
                    f"but no android:exported",
                    "Required since API 31. The build fails, or the component "
                    "silently becomes unreachable.",
                    f, line_of(text, m.start()),
                    'Set android:exported="true" only if another app must reach '
                    'it, otherwise "false".',
                ))

        if 'android:name="android.permission.SCHEDULE_EXACT_ALARM"' in text:
            out.append(Finding(
                "medium", "EXACT_ALARM",
                "SCHEDULE_EXACT_ALARM is declared",
                "Revocable by the user and scrutinised by Play. If your use case "
                "is alarms/timers the user set, USE_EXACT_ALARM is the honest "
                "declaration; otherwise consider WorkManager.",
                f, line_of(text, text.index("SCHEDULE_EXACT_ALARM")),
            ))

        if 'android:name="android.permission.MANAGE_EXTERNAL_STORAGE"' in text:
            out.append(Finding(
                "medium", "ALL_FILES_ACCESS",
                "MANAGE_EXTERNAL_STORAGE is declared",
                "All-files access needs a Play policy declaration and is rejected "
                "for most app categories.",
                f, line_of(text, text.index("MANAGE_EXTERNAL_STORAGE")),
            ))

        for m in re.finditer(r'android:screenOrientation\s*=\s*"([^"]+)"', text):
            out.append(Finding(
                "low", "ORIENTATION_LOCK",
                f'android:screenOrientation="{m.group(1)}" may be ignored',
                "For apps targeting API 36, orientation and resizability "
                "restrictions are ignored on displays wider than 600dp. The "
                "activity will be rotated and resized regardless.",
                f, line_of(text, m.start()),
                "Test on a tablet or foldable and make the layout adaptive.",
            ))
            break
    return out


SOURCE_PATTERNS = [
    (
        "medium", "SYSTEM_BAR_COLOR",
        r"\b(setStatusBarColor|setNavigationBarColor)\b",
        "Deprecated and a no-op from API 35",
        "These calls do nothing once edge-to-edge is enforced. Draw your own "
        "scrim behind the system bars instead.",
    ),
    (
        "medium", "FGS_START_NO_TYPE",
        r"startForeground\s*\(\s*[^,]+,\s*[^,)]+\)",
        "startForeground() called without a service type argument",
        "Verify the service declares foregroundServiceType in the manifest. "
        "Without it this throws on API 34+.",
    ),
    (
        "low", "JOB_IMPORTANT_WHILE_FOREGROUND",
        r"setImportantWhileForeground",
        "setImportantWhileForeground() is removed",
        "This JobInfo API no longer has any effect and is being removed. Use an "
        "expedited job or a foreground service.",
    ),
    (
        "low", "ON_BACK_PRESSED",
        r"override\s+fun\s+onBackPressed|public\s+void\s+onBackPressed",
        "onBackPressed() override found",
        "Predictive back is enabled by default for apps targeting API 36, and "
        "onBackPressed() is not called in that model.",
    ),
    (
        "low", "GET_EXTERNAL_STORAGE_DIR",
        r"Environment\.getExternalStorageDirectory",
        "getExternalStorageDirectory() is deprecated",
        "Scoped storage makes this path unwritable for most apps. Use "
        "MediaStore or app-specific directories.",
    ),
    (
        "info", "IMPLICIT_RECEIVER",
        r"registerReceiver\s*\(",
        "registerReceiver() call - check the exported flag",
        "On API 34+ a runtime-registered receiver for a non-system broadcast "
        "must pass RECEIVER_EXPORTED or RECEIVER_NOT_EXPORTED.",
    ),
]


def check_edge_to_edge(p: Project) -> list[Finding]:
    out: list[Finding] = []
    for path in p.xml_files + p.manifests:
        text = read(path)
        m = re.search(r"windowOptOutEdgeToEdgeEnforcement", text)
        if not m:
            continue
        out.append(Finding(
            "high", "EDGE_TO_EDGE_OPTOUT",
            "windowOptOutEdgeToEdgeEnforcement is set",
            "This opt-out is ignored for apps targeting API 36. The window goes "
            "edge-to-edge whether you asked for it or not, so bottom bars, FABs "
            "and the last list item end up under the navigation bar.",
            rel(p.root, path), line_of(text, m.start()),
            "Remove the opt-out and consume insets properly - see "
            "docs/02-edge-to-edge.md.",
        ))
    return out


def check_sources(p: Project) -> list[Finding]:
    out: list[Finding] = []
    counts: dict[str, int] = {}
    first: dict[str, tuple[str, int]] = {}
    for path in p.source_files:
        text = read(path)
        if not text:
            continue
        f = rel(p.root, path)
        for severity, code, pattern, title, detail in SOURCE_PATTERNS:
            for m in re.finditer(pattern, text):
                counts[code] = counts.get(code, 0) + 1
                first.setdefault(code, (f, line_of(text, m.start())))
    for severity, code, pattern, title, detail in SOURCE_PATTERNS:
        n = counts.get(code, 0)
        if not n:
            continue
        f, ln = first[code]
        suffix = "" if n == 1 else f" ({n} occurrences, first shown)"
        out.append(Finding(severity, code, title + suffix, detail, f, ln))
    return out


def check_native(p: Project) -> list[Finding]:
    out: list[Finding] = []
    if not p.native_libs and not p.native_build:
        out.append(Finding(
            "info", "NATIVE_NONE",
            "No native code detected",
            "No .so files, CMakeLists.txt or Android.mk found, so the 16 KB page "
            "size requirement most likely does not apply. Third-party AARs can "
            "still ship native libraries - check your merged APK to be sure.",
        ))
        return out

    where = [rel(p.root, x) for x in (p.native_libs or p.native_build)][:5]
    out.append(Finding(
        "high", "NATIVE_16KB",
        "Native code present - 16 KB page size support is required",
        "Apps with native code targeting API 36 must support 16 KB memory pages "
        "to run on devices that use them. Misaligned ELF segments crash at load "
        "time on those devices, and the failure does not reproduce on a 4 KB "
        "emulator. Detected in: " + ", ".join(where),
        fix="Build with NDK r28+ (or pass -Wl,-z,max-page-size=16384), then "
            "verify each .so with:\n"
            "  llvm-readelf --program-headers lib.so | grep LOAD\n"
            "and confirm the alignment field is 2**14. Run tools/check_so_alignment.sh "
            "over your merged APK.",
    ))

    for path in p.native_libs:
        f = rel(p.root, path)
        if "/armeabi-v7a/" in f or "/x86/" in f:
            out.append(Finding(
                "low", "NATIVE_32BIT_ABI",
                "32-bit ABI native libraries present",
                "16 KB page support applies to 64-bit ABIs. Keep 32-bit slices "
                "only if you still ship to 32-bit devices.",
                f,
            ))
            break
    return out


def check_play_hygiene(p: Project) -> list[Finding]:
    out: list[Finding] = []
    has_bundle = False
    for path in p.gradle_files:
        text = read(path)
        if re.search(r"\bbundle\s*\{", text):
            has_bundle = True
        if re.search(r"minifyEnabled\s+false|isMinifyEnabled\s*=\s*false", text):
            out.append(Finding(
                "low", "R8_DISABLED",
                "R8 appears disabled for a build type",
                "Not an API 36 blocker, but shipping unminified release builds "
                "makes crash triage harder and the download bigger.",
                rel(p.root, path),
            ))
    if not has_bundle:
        out.append(Finding(
            "info", "AAB_CONFIG",
            "No explicit bundle {} configuration found",
            "Play requires an Android App Bundle for new uploads. Defaults are "
            "usually fine; this is a reminder, not a defect.",
        ))
    return out


CHECKS = (
    check_sdk_levels,
    check_toolchain,
    check_manifests,
    check_edge_to_edge,
    check_sources,
    check_native,
    check_play_hygiene,
)


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------

ICON = {"high": "[HIGH]", "medium": "[MED ]", "low": "[LOW ]", "info": "[INFO]"}


def report_text(findings: list[Finding], project_root: Path) -> str:
    lines = [
        "",
        "API 36 migration audit",
        f"project: {project_root}",
        "",
    ]
    if not findings:
        lines.append("No findings. Verify with a real build before you celebrate.")
        return "\n".join(lines)

    by_sev: dict[str, list[Finding]] = {s: [] for s in SEVERITIES}
    for f in findings:
        by_sev[f.severity].append(f)

    summary = "  ".join(
        f"{s}: {len(by_sev[s])}" for s in SEVERITIES if by_sev[s]
    )
    lines += [f"summary: {summary}", ""]

    for sev in SEVERITIES:
        for f in by_sev[sev]:
            loc = f.location()
            lines.append(f"{ICON[sev]} {f.code}  {f.title}")
            if loc:
                lines.append(f"        at {loc}")
            for chunk in f.detail.split("\n"):
                lines.append(f"        {chunk}")
            if f.fix:
                for i, chunk in enumerate(f.fix.split("\n")):
                    prefix = "        fix: " if i == 0 else "             "
                    lines.append(prefix + chunk)
            lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Audit an Android project for the Play API 36 requirement."
    )
    ap.add_argument("project", nargs="?", default=".", help="project root")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument(
        "--fail-on", choices=SEVERITIES + ("never",), default="never",
        help="exit 1 if any finding is at or above this severity (CI gate)",
    )
    args = ap.parse_args(argv)

    root = Path(args.project).resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    project = scan(root)
    findings: list[Finding] = []
    for check in CHECKS:
        findings.extend(check(project))

    findings.sort(key=lambda f: (SEVERITY_RANK[f.severity], f.code, f.file))

    if args.json:
        print(json.dumps(
            {"project": str(root), "findings": [asdict(f) for f in findings]},
            indent=2,
        ))
    else:
        print(report_text(findings, root))

    if args.fail_on != "never":
        gate = SEVERITY_RANK[args.fail_on]
        if any(SEVERITY_RANK[f.severity] <= gate for f in findings):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
