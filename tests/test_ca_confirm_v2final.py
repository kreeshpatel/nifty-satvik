"""v2-final confirm-or-exit (SHADOW): the shadow-only bc split parser fallback (owner 2026-12-08, B1)."""


def test_shadow_parser_reads_a_split_text_without_rs_and_leaves_the_live_parser_alone():
    """Owner 2026-12-08 (B1, FAULT_REGISTER row 36): v2-final (shadow) reads "FV SPLT FRM RS 10 TO 2" as a 10 -> 2
    split; the live CA-engine parser and v2 are unchanged; a text truncated before the new face value gives none."""
    from nq.data import ca_confirm as CC
    from nq.data.ca_engine import parse_announcement
    src = {"source": "bc", "detail": "FV SPLT FRM RS 10 TO 2"}
    assert parse_announcement(src["detail"]).get("factor") is None          # live parser: unchanged
    assert CC.source_factor(src) is None                                     # v2: unchanged
    assert CC.source_factor_v2final(src) == 0.2                              # v2-final shadow: read
    assert CC.source_factor_v2final({"source": "bc", "detail": "FV SPLT FRM RS 177.27 TO"}) is None
    assert CC.source_factor_v2final({"source": "bc", "detail": "FV SPLT FRM RS 10 TO 20"}) is None
    assert CC.source_factor_v2final({"source": "vendor", "detail": "FV SPLT FRM RS 10 TO 2"}) is None
