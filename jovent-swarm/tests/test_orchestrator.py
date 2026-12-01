import json
import threading
import time
from datetime import datetime, timedelta, timezone

from helpers import TempStoreCase
from jovent.orchestrator import Orchestrator, infer_scale, plan_discovery, size_concurrency
from jovent.sources import SourceError

REMOTIVE = {"jobs": [
    {"id": 1, "url": "https://remotive.com/remote-jobs/1", "title": "Senior Frontend Developer", "company_name": "Acme",
     "job_type": "full_time", "candidate_required_location": "Worldwide", "salary": "$4,000 - $5,000 per month",
     "description": "<p>3+ years React and TypeScript</p>", "tags": ["react"]},
    {"id": 2, "url": "https://remotive.com/remote-jobs/2", "title": "Office Assistant", "company_name": "Beta",
     "job_type": "full_time", "description": "Admin"}]}
REMOTEOK = [{"legal": "notice"},
            {"id": 9, "position": "Frontend Developer", "company": "Acme", "url": "https://remoteok.com/9",
             "description": "React", "tags": ["react"], "salary_min": 60000, "salary_max": 80000}]
WWR = """<rss><channel><item><title>Gamma: Full Stack Developer</title><link>https://weworkremotely.com/x</link>
<description>Node.js and React</description><region>Anywhere</region><pubDate>Mon, 30 Nov 2026 10:00:00 +0000</pubDate>
<guid>x</guid></item></channel></rss>"""


class MockHttp:
    """Mock HTTP layer: tracks concurrency and can fail N times per host."""

    def __init__(self, fail_first=None, permanent_fail=None, delay=0.05):
        self.fail_first = dict(fail_first or {})
        self.permanent_fail = set(permanent_fail or ())
        self.delay, self.active, self.max_active, self.calls = delay, 0, 0, []
        self.lock = threading.Lock()

    def __call__(self, url):
        with self.lock:
            self.calls.append(url)
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            time.sleep(self.delay)
            for host in self.permanent_fail:
                if host in url:
                    raise SourceError("HTTP 403", retryable=False)
            for host, n in self.fail_first.items():
                if host in url and n > 0:
                    self.fail_first[host] = n - 1
                    raise SourceError("HTTP 503", retryable=True)
            if "remotive" in url:
                return json.dumps(REMOTIVE)
            if "remoteok" in url:
                return json.dumps(REMOTEOK)
            if "weworkremotely" in url:
                return WWR
            if "arbeitnow" in url:
                return json.dumps({"data": []})
            raise SourceError("unknown host", retryable=False)
        finally:
            with self.lock:
                self.active -= 1


class Planning(TempStoreCase):
    def test_plan_splits_sources_and_dedupes(self):
        prof = self.make_profile()
        tasks = plan_discovery(prof, {"queries": ["Frontend Developer", "frontend developer", "React Developer"],
                                      "companies": ["Vercel"], "ats_boards": [{"type": "greenhouse", "board": "vercel"}]})
        keys = [t["dedupe_key"] for t in tasks]
        self.assertEqual(len(keys), len(set(keys)))
        adapters = [t for t in tasks if t["kind"] == "adapter"]
        agents = [t for t in tasks if t["kind"] == "agent"]
        self.assertEqual(len(adapters), 2 * 4 + 1)  # 2 unique queries × 4 boards + greenhouse
        self.assertTrue(any(t["role"] == "company-research" for t in agents))

    def test_concurrency_sizing(self):
        self.assertEqual(size_concurrency(3, "large"), 3)
        self.assertEqual(size_concurrency(200, "small"), 5)
        self.assertEqual(size_concurrency(200, "max"), 100)
        self.assertEqual(size_concurrency(500, "standard", override=250), 100)
        self.assertEqual(infer_scale(50), "standard")
        self.assertEqual(infer_scale(10), "small")


class AdapterExecution(TempStoreCase):
    def run_with(self, http, **req):
        prof = self.make_profile()
        orch = Orchestrator(self.store, http)
        run = orch.create_run(prof, {"queries": ["Frontend Developer"], "agent_sources": [],
                                     "sources": ["remotive", "remoteok", "weworkremotely", "arbeitnow"], **req})
        return orch, run

    def test_parallel_execution_and_shared_db(self):
        http = MockHttp(delay=0.2)
        orch, run = self.run_with(http, concurrency=4)
        stats = orch.run_adapter_tasks(run["run_id"], backoff_s=0)
        self.assertEqual(stats["done"], 4)
        self.assertGreaterEqual(http.max_active, 2, "adapters should run concurrently")
        prog = orch.progress(run["run_id"])
        self.assertEqual(prog["status"], "completed")
        titles = {j["title"] for j in orch.jobs.all()}
        self.assertIn("Senior Frontend Developer", titles)
        self.assertNotIn("Office Assistant", titles)  # filtered by query
        self.assertNotIn("Full Stack Developer", titles)

    def test_retry_then_success_and_isolated_failure(self):
        http = MockHttp(fail_first={"remotive": 1}, permanent_fail={"remoteok"}, delay=0)
        orch, run = self.run_with(http)
        stats = orch.run_adapter_tasks(run["run_id"], backoff_s=0)
        prog = orch.progress(run["run_id"])
        self.assertEqual(stats["retried"], 1)
        self.assertEqual(prog["tasks"]["failed"], 1)  # remoteok, non-retryable
        self.assertEqual(prog["tasks"]["done"], 3)
        self.assertEqual(prog["status"], "completed")  # one failure doesn't fail the swarm
        self.assertEqual(prog["failures"][0]["source"], "remoteok")

    def test_cache_prevents_repeated_searches(self):
        http = MockHttp(delay=0)
        orch, run = self.run_with(http)
        orch.run_adapter_tasks(run["run_id"], backoff_s=0)
        n = len(http.calls)
        orch2, run2 = self.run_with(http)
        orch2.run_adapter_tasks(run2["run_id"], backoff_s=0)
        self.assertEqual(len(http.calls), n)
        _, run3 = self.run_with(http, refresh=True)
        orch2.run_adapter_tasks(run3["run_id"], backoff_s=0)
        self.assertGreater(len(http.calls), n)

    def test_cancel(self):
        orch, run = self.run_with(MockHttp())
        orch.cancel(run["run_id"])
        self.assertEqual(orch.progress(run["run_id"])["tasks"]["cancelled"], 4)
        self.assertEqual(orch.run_adapter_tasks(run["run_id"], backoff_s=0)["done"], 0)


class AgentTasks(TempStoreCase):
    def setUp(self):
        super().setUp()
        self.prof = self.make_profile()
        self.orch = Orchestrator(self.store, MockHttp())
        self.run = self.orch.create_run(self.prof, {"queries": ["Frontend Developer"], "sources": [],
                                                    "agent_sources": ["web_search", "linkedin", "company_careers"]})
        self.rid = self.run["run_id"]

    def test_claim_returns_private_briefs_and_leases(self):
        briefs = self.orch.claim_agent_tasks(self.rid, n=2)
        self.assertEqual(len(briefs), 2)
        b = briefs[0]
        for key in ("role_instructions", "candidate_context", "output_schema", "forbidden", "limits", "report"):
            self.assertIn(key, b)
        self.assertTrue(b["role_instructions"].endswith("agents/job-discovery.md"))
        self.assertNotIn("alex.rivera@example.com", json.dumps(b))
        self.assertEqual(len(self.orch.claim_agent_tasks(self.rid)), 1)  # remaining one
        self.assertEqual(self.orch.claim_agent_tasks(self.rid), [])

    def test_ingest_validates_and_is_idempotent(self):
        b = self.orch.claim_agent_tasks(self.rid, n=1)[0]
        res = self.orch.ingest_results(self.rid, b["task_id"], [
            {"title": "Frontend Developer", "company": "Delta", "url": "https://jobs.lever.co/delta/1", "description": "React"},
            {"title": "No URL"},
            {"title": "Bad", "url": "/relative", "secret_field": 1},
        ])
        self.assertEqual(res["inserted"], 1)
        self.assertEqual(len(res["rejected"]), 2)
        with self.assertRaises(RuntimeError):
            self.orch.ingest_results(self.rid, b["task_id"], [])

    def test_expired_lease_is_reclaimed_and_retries_capped(self):
        b = self.orch.claim_agent_tasks(self.rid, n=1)[0]
        run = self.orch.load(self.rid)
        past = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
        run["tasks"][b["task_id"]]["lease_expires"] = past
        self.store.write("runs", self.rid, run)
        again = self.orch.claim_agent_tasks(self.rid, n=3)
        self.assertIn(b["task_id"], [x["task_id"] for x in again])
        t = self.orch.fail_task(self.rid, b["task_id"], "login wall", retryable=False)
        self.assertEqual(t["status"], "failed")

    def test_fail_with_retry_requeues(self):
        b = self.orch.claim_agent_tasks(self.rid, n=1)[0]
        self.assertEqual(self.orch.fail_task(self.rid, b["task_id"], "timeout")["status"], "pending")
