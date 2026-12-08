"""명령줄 인터페이스.

  python -m jeokgyeok replay --profile a --stop-at-approval
  python -m jeokgyeok resume --run runs/<run_id> --thread <id> --decision reject
  python -m jeokgyeok eval
  python -m jeokgyeok extraction
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .llm import load_env

ROOT = Path(__file__).resolve().parents[2]


def _load_ledger(path: Path):
    from .ledger import Ledger

    return Ledger(path)


def _rebuild_context(run_dir: Path):
    """저장된 실행 문맥으로 RunContext를 다시 만든다. 승인 재개용."""
    from .runtime import AuditLog, RunContext

    meta = json.loads((run_dir / "context.json").read_text(encoding="utf-8"))
    from .normalize import load_posting, load_profile

    postings = {
        p.posting_id: p for p in (load_posting(x) for x in sorted(Path(meta["postings_dir"]).glob("*.json")))
    }
    for extra in meta.get("revision_files", []):
        p = load_posting(extra)
        postings[p.posting_id] = p
    profile = load_profile(meta["profile_path"])
    ctx = RunContext(
        run_id=meta["run_id"],
        now=datetime.fromisoformat(meta["now"]),
        postings=postings,
        requirements={},
        profile=profile,
        ledger=_load_ledger(Path(meta["ledger_path"])),
        commute=meta["commute"],
        workdir=run_dir,
        audit=AuditLog(run_dir / "audit.jsonl", meta["run_id"]),
    )
    return ctx


def cmd_replay(args: argparse.Namespace) -> int:
    from .replay import replay

    load_env(ROOT.parent / ".env", ROOT / ".env")
    checkpointer = None
    run_dir = Path(args.run_dir)
    run_id = args.run_id or (datetime.now().strftime("%Y%m%dT%H%M%S") + "-demo")
    cm = None
    if args.sqlite:
        from langgraph.checkpoint.sqlite import SqliteSaver

        (run_dir / run_id).mkdir(parents=True, exist_ok=True)
        cm = SqliteSaver.from_conn_string(str(run_dir / run_id / "state.sqlite"))
        checkpointer = cm.__enter__()

    out = replay(
        data_dir=ROOT / "data",
        profile_id=args.profile,
        events_path=Path(args.events),
        run_root=run_dir,
        run_agents=not args.no_agent,
        stop_at_approval=args.stop_at_approval,
        checkpointer=checkpointer,
        run_id=run_id,
        skip=args.skip,
        limit=args.limit,
    )
    ctx = out["ctx"]
    summary = out["summary"]

    meta = {
        "run_id": ctx.run_id,
        "now": ctx.now.isoformat(),
        "profile_path": str(ROOT / "data" / "profile" / f"{args.profile}.json"),
        "postings_dir": str(ROOT / "data" / "postings"),
        "revision_files": [str(p) for p in (ROOT / "data" / "revisions").glob("*.json")],
        "ledger_path": str(ctx.ledger.path),
        "commute": ctx.commute,
    }
    (ctx.workdir / "context.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"run {ctx.run_id}: 이벤트 {summary['events']}건, 알림 {summary['notified']}건, 침묵 {summary['silent']}건")
    for r in out["results"]:
        mark = "알림" if r.notified else "침묵"
        print(f"  [{mark}] {r.event_id} {r.posting_id:20} {r.status:13} {r.reason}")
        if r.question:
            print(f"         질문: {r.question}")
    if summary["pending_approvals"]:
        print("\n승인 대기:")
        for pending in summary["pending_approvals"]:
            print(f"  {pending['event_id']} thread={pending['thread_id']} {pending['interrupts']}")
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    from .agent import resume_agent

    load_env(ROOT.parent / ".env", ROOT / ".env")
    run_dir = Path(args.run)
    from langgraph.checkpoint.sqlite import SqliteSaver

    ctx = _rebuild_context(run_dir)
    cm = SqliteSaver.from_conn_string(str(run_dir / "state.sqlite"))
    checkpointer = cm.__enter__()
    try:
        decision = {"type": args.decision}
        if args.decision == "reject":
            decision["message"] = args.message or "이번에는 진행하지 않는다."
        run = resume_agent(ctx, args.thread, [decision], checkpointer=checkpointer)
    finally:
        cm.__exit__(None, None, None)

    print(f"resume {args.thread} → pending={bool(run.pending)}")
    print(run.final_text or "(요약 없음)")
    if args.decision == "reject":
        from .policy import reject

        for posting_id, entry in ctx.ledger.entries.items():
            if entry.state.value == "awaiting_approval" or args.posting_id == posting_id:
                reject(entry, ctx.now, args.message or "사용자 거절")
        ctx.ledger.save()
    return 0


def cmd_extraction(args: argparse.Namespace) -> int:
    import subprocess

    return subprocess.call([sys.executable, str(ROOT / "scripts" / "extract_all.py")] + (["--live"] if args.live else []))


def cmd_eval(args: argparse.Namespace) -> int:
    from .evaluate import run_evaluation

    load_env(ROOT.parent / ".env", ROOT / ".env")
    report = run_evaluation(ROOT, profile_id=args.profile)
    print(json.dumps({k: v for k, v in report.items() if k != "details"}, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jeokgyeok", description="적격 — 자격 판정 우선 기회 탐색 에이전트")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("replay", help="이벤트 스트림 재생")
    p.add_argument("--profile", default="a")
    p.add_argument("--events", default=str(ROOT / "data" / "events" / "main.jsonl"))
    p.add_argument("--run-dir", default=str(ROOT / "runs"))
    p.add_argument("--run-id", default=None)
    p.add_argument("--no-agent", action="store_true", help="LLM 없이 판정·정책만 실행")
    p.add_argument("--stop-at-approval", action="store_true")
    p.add_argument("--sqlite", action="store_true", help="체크포인트를 SQLite에 저장")
    p.add_argument("--skip", type=int, default=0, help="앞에서 건너뛸 이벤트 수")
    p.add_argument("--limit", type=int, default=None, help="이번 실행에서 처리할 이벤트 수")
    p.set_defaults(func=cmd_replay)

    p = sub.add_parser("resume", help="승인 대기 실행 재개")
    p.add_argument("--run", required=True)
    p.add_argument("--thread", required=True)
    p.add_argument("--decision", choices=["approve", "reject"], default="approve")
    p.add_argument("--message", default=None)
    p.add_argument("--posting-id", default=None)
    p.set_defaults(func=cmd_resume)

    p = sub.add_parser("extraction", help="요건 추출 캐시 생성/확인")
    p.add_argument("--live", action="store_true")
    p.set_defaults(func=cmd_extraction)

    p = sub.add_parser("eval", help="평가 하네스 실행")
    p.add_argument("--profile", default="a")
    p.set_defaults(func=cmd_eval)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
