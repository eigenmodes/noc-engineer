import json

import noc


def run(capsys, *argv):
    code = noc.main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_health_reports_configuration(env, capsys):
    env.section("jira")["customer_jql"] = "TBD"
    code, res = run(capsys, "health")
    assert code == 0
    assert res["data"]["prometheus"] == "configured"
    assert res["data"]["jira_customer_jql"] == "not_configured"
    assert res["data"]["anomaly_checks"] == "1/1 configured"
    assert res["data"]["jira_comment"] == "disabled"


def test_not_configured_is_an_error_not_healthy(env, capsys):
    env.section("prometheus")["url"] = "TBD"
    code, res = run(capsys, "metrics", "up")
    assert code == 1 and res["error"]["code"] == "not_configured"


def test_metrics_range_is_summarised(env, fake, capsys):
    series = [{"metric": {"instance": f"s{i}"}, "values": [[1, "1"], [2, "3"]]} for i in range(3)]
    fake({"/api/v1/query_range": lambda *a: {"status": "success", "data": {"result": series}}})
    code, res = run(capsys, "metrics", "sum by (instance) (x)", "--start", "-1h")
    assert code == 0
    s = res["data"]["series"][0]
    assert (s["min"], s["max"], s["points"]) == (1.0, 3.0, 2)


def test_logs_group_by_first_seen(env, fake, capsys):
    body = {"hits": {"total": {"value": 1}, "hits": [{"_source": {"@timestamp": "t", "message": "boom", "pod": "p1"}}]},
            "aggregations": {"by": {"buckets": [{"key": "E1", "doc_count": 4, "first_seen": {"value_as_string": "t0"}}]}}}
    f = fake({"/_search": lambda *a: body})
    code, res = run(capsys, "logs", "level:error", "--group-by", "error.code")
    assert code == 0 and res["data"]["groups"][0] == {"value": "E1", "count": 4, "first_seen": "t0"}
    assert "aggs" in f.calls[0][3]


GOOD = {"investigation_id": "i1", "fingerprint": "fp1", "status": "HIGH_CONFIDENCE", "headline": "loss at capture since 10:00",
        "suspected_location": {"hop": "capture_app", "instances": ["s1"]},
        "evidence": [{"ref": "e1", "tool": "noc.py metrics", "query": "q", "observation": "drops x10"}],
        "candidates": [{"location": {"hop": "capture_app"}, "verdict": "supported", "evidence_for": ["e1"]}],
        "next_check": "check NIC ring buffer"}


def test_jira_comment_disabled_by_default(env, tmp_path, capsys):
    p = tmp_path / "inv.json"
    p.write_text(json.dumps(GOOD))
    code, res = run(capsys, "jira-comment", "CUST-1", "--file", str(p))
    assert code == 1 and res["error"]["code"] == "permission_denied"


def test_jira_comment_validated_posted_once(env, fake, tmp_path, capsys):
    env.section("jira")["allow_comment"] = "true"
    posted = []
    fake({"/comment": lambda m, u, p, b: posted.append(b["body"]) if m == "POST" else {"comments": [{"body": x} for x in posted]}})
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({**GOOD, "status": "CONFIRMED"}))
    code, res = run(capsys, "jira-comment", "CUST-1", "--file", str(bad))
    assert code == 1 and res["error"]["code"] == "validation_failed" and not posted

    good = tmp_path / "good.json"
    good.write_text(json.dumps(GOOD))
    assert run(capsys, "jira-comment", "CUST-1", "--file", str(good))[1]["data"]["posted"] is True
    assert run(capsys, "jira-comment", "CUST-1", "--file", str(good))[1]["data"]["posted"] is False
    assert len(posted) == 1 and "[noc-engineer:fp1:i1]" in posted[0]


def test_known_hops_enforced(env, fake, tmp_path, capsys):
    env.section("jira")["allow_comment"] = "true"
    env.config()["pipeline"] = {"hops": ["kafka_ingest"]}
    p = tmp_path / "inv.json"
    p.write_text(json.dumps(GOOD))
    code, res = run(capsys, "jira-comment", "CUST-1", "--file", str(p))
    assert code == 1 and "unknown hop" in res["error"]["message"]


def test_empty_metrics_is_not_healthy(env, fake, capsys):
    fake({"/api/v1/query_range": lambda *a: {"status": "success", "data": {"result": []}}})
    code, res = run(capsys, "metrics", 'rate(drops_total{host="srv7"}[5m])')
    assert code == 0 and res["ok"] is True                      # the query worked: ok does not change
    assert res["result"] == "empty" and res["complete"] is True
    assert "empty is not healthy" in res["note"]


def test_partial_metrics_from_thanos(env, fake, capsys):
    series = [{"metric": {"instance": "s1"}, "values": [[1, "1"]]}]
    fake({"/api/v1/query_range": lambda *a: {"status": "success", "warnings": ["store gw-2 unavailable"],
                                             "data": {"result": series}}})
    code, res = run(capsys, "metrics", "x")
    assert res["result"] == "data" and res["complete"] is False
    assert res["warnings"] == ["store gw-2 unavailable"] and "incomplete data" in res["note"]


def test_metrics_at_empty(env, fake, capsys):
    fake({"/api/v1/query": lambda *a: {"status": "success", "data": {"result": []}}})
    code, res = run(capsys, "metrics-at", "x", "--at", "-1h")
    assert res["result"] == "empty" and "empty is not healthy" in res["note"]


def test_logs_empty_and_partial(env, fake, capsys):
    fake({"/_search": lambda *a: {"hits": {"total": {"value": 0}, "hits": []}, "timed_out": True,
                                  "_shards": {"total": 10, "failed": 3}}})
    code, res = run(capsys, "logs", "level:error")
    assert res["ok"] is True and res["result"] == "empty" and res["complete"] is False
    assert res["warnings"] == ["the search timed out: results are partial", "3 of 10 shards failed"]
    assert "may be in the part that did not answer" in res["note"] and "no matching logs" not in res["note"]


def test_full_metrics_have_no_note(env, fake, capsys):
    series = [{"metric": {"instance": "s1"}, "values": [[1, "1"]]}]
    fake({"/api/v1/query_range": lambda *a: {"status": "success", "data": {"result": series}}})
    code, res = run(capsys, "metrics", "x")
    assert res["result"] == "data" and res["complete"] is True and "note" not in res and "warnings" not in res


def test_promql_annotations_are_not_partial(env, fake, capsys):
    series = [{"metric": {"instance": "s1"}, "values": [[1, "1"]]}]
    fake({"/api/v1/query_range": lambda *a: {
        "status": "success", "data": {"result": series},
        "warnings": ["PromQL warning: encountered a mix of histograms and floats"],
        "infos": ["PromQL info: metric might not be a counter, name does not end in _total"]}})
    code, res = run(capsys, "metrics", "rate(x[5m])")
    assert res["complete"] is True and "warnings" not in res and "note" not in res
    assert len(res["query_notes"]) == 2


def test_metrics_at_scalar_and_range_selector(env, fake, capsys):
    fake({"/api/v1/query": lambda *a: {"status": "success", "data": {"resultType": "scalar", "result": [1, "2"]}}})
    code, res = run(capsys, "metrics-at", "1+1")
    assert code == 0 and res["result"] == "data" and res["data"]["result"] == [{"labels": {}, "value": 2.0}]
    fake({"/api/v1/query": lambda *a: {"status": "success", "data": {"resultType": "matrix", "result": [
        {"metric": {"instance": "s1"}, "values": [[1, "4"], [2, "5"]]}]}}})
    code, res = run(capsys, "metrics-at", "x[5m]")
    assert code == 0 and res["data"]["result"] == [{"labels": {"instance": "s1"}, "value": 5.0}]


def test_truncation_keeps_the_earlier_note(env, fake, capsys, monkeypatch):
    monkeypatch.setattr(noc, "MAX_OUT", 200)
    fake({"/api/v1/query_range": lambda *a: {"status": "success", "warnings": ["store gw-2 unavailable"],
                                             "data": {"result": [{"metric": {"i": "s"}, "values": [[1, "1"]] * 50}]}}})
    code, res = run(capsys, "metrics", "x")
    assert res["truncated"] is True and "incomplete data" in res["note"] and "result too large" in res["note"]


def test_nan_only_is_not_data_and_partial_empty_note(env, fake, capsys):
    fake({"/api/v1/query": lambda *a: {"status": "success", "data": {"resultType": "scalar", "result": [1, "NaN"]}}})
    code, res = run(capsys, "metrics-at", 'scalar(sum(up{job="nope"}))')
    assert res["result"] == "empty"
    fake({"/api/v1/query": lambda *a: {"status": "success", "warnings": ["No StoreAPIs matched for this query"],
                                       "data": {"resultType": "vector", "result": []}}})
    code, res = run(capsys, "metrics-at", "x")
    assert res["complete"] is False and "may be in the part that did not answer" in res["note"]
    assert "empty is not healthy" not in res["note"]


def test_metrics_at_cap_and_infos(env, fake, capsys):
    rows = [{"metric": {"i": str(i)}, "value": [1, "1"]} for i in range(60)]
    fake({"/api/v1/query": lambda *a: {"status": "success", "infos": ["metric might not be a counter"],
                                       "data": {"resultType": "vector", "result": rows}}})
    code, res = run(capsys, "metrics-at", "x")
    assert res["truncated"] is True and "60 series, showing 50" in res["note"] and len(res["data"]["result"]) == 50
    assert res["complete"] is True and res["query_notes"] == ["metric might not be a counter"]


def test_native_histogram_range_does_not_crash(env, fake, capsys):
    fake({"/api/v1/query_range": lambda *a: {"status": "success", "data": {"result": [
        {"metric": {"i": "s"}, "histograms": [[1, {"count": "3"}]]}]}}})
    code, res = run(capsys, "metrics", "h")
    assert code == 0 and res["result"] == "empty"


def test_logs_skipped_clusters_and_capped_groups(env, fake, capsys):
    body = {"hits": {"total": {"value": 9}, "hits": []}, "_clusters": {"total": 3, "skipped": 1},
            "aggregations": {"by": {"sum_other_doc_count": 40, "buckets": [{"key": "E1", "doc_count": 4}]}}}
    fake({"/_search": lambda *a: body})
    code, res = run(capsys, "logs", "level:error", "--group-by", "error.code")
    assert res["warnings"] == ["1 of 3 remote clusters skipped"] and "40 more" in res["data"]["groups_note"]
