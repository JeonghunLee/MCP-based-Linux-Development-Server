"""Where a pipeline reports after its last run, besides its result folder and the Main MCP."""

from main_mcp.config import PipelineConfig, load_local_llm_config
from pipeline_runner import db_branch
from pipeline_runner.documents import FORMATS, convert
from pipeline_runner.pipeline import PipelineReport
from pipeline_runner.results import ResultFolder
from sub_mcp.local_llm.work import describe_problems, summarize
from sub_mcp.local_llm.work_queue import ticket

LOCAL_LLM = "local-llm"


def send_reports(config: PipelineConfig, results: ResultFolder, reports: list[PipelineReport], agent: str) -> list[str]:
    """Report to the places in "report" of the pipeline, and return what happened. The result of the runs never changes."""
    lines, summary = [], ""
    if LOCAL_LLM in config.report and (problems := describe_problems(reports, warnings=True)):
        try:
            llm = load_local_llm_config()
            with ticket(llm, agent, f"Summarize the problems of pipeline {config.name}", "low") as job:
                summary = summarize(job, llm, problems)
                job.add("Summary", summary)
            results.add_summary(llm.model, summary)
            lines.append(f"Summary by {llm.model} (unverified):\n{summary}")
        except Exception as exc:
            lines.append(f"No summary by the local LLM: {exc}")
    for kind in FORMATS:
        if kind in config.report and results.path and (results.path / "report.md").exists():
            try:
                lines.append(f"Report as {kind}: {convert(results.path, kind)}")
            except Exception as exc:
                lines.append(f"No report as {kind}: {exc}")
    if db_branch.PLACE in config.report and any(not report.stopped for report in reports):
        try:
            published = db_branch.publish(config, results, reports, summary)
            lines.append(f"Report on GitHub: {published.address}")
            if published.page:
                lines.append(published.problem or f"Result page, in about two minutes: {published.page}")
        except Exception as exc:
            lines.append(f"No report on GitHub: {exc}")
    return lines
