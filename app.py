import pandas as pd
import streamlit as st

from engine.catalog import load_catalog
from engine.matcher import triage
from engine.ai_fallback import make_classifier
from engine.grouping import root_causes
from engine.preflight import load_northwind, preflight
from engine.cards import card_text

st.set_page_config(page_title="Sync Doctor for Ramp + NetSuite", page_icon="🩺", layout="centered")

AI_LIMIT = 25  # AI calls per visitor session
REQUIRED = {"object_id", "amount", "raw_error"}
EXPECTED = ["object_id", "object_type", "amount", "vendor", "ramp_entity", "date", "raw_error"]
SAMPLE_PATH = "data/sample_failures.csv"
OWNER_COLORS = {"Ramp admin": "violet", "NetSuite admin": "orange",
                "AP team": "green", "Controller": "blue"}

# Errors to try in "Diagnose one error". Rule texts are catalog examples, so they match
# exactly. AI_EXAMPLES are reworded errors from docs/ai_validation.md, where the AI picked
# the right row; they're offered only when the AI is on, so every example gives an answer.
EXAMPLES = {
    "Subsidiary not mapped": "Could not determine the correct NetSuite Subsidiary for this bill. "
                             "Ensure this entity is associated with a NetSuite subsidiary within "
                             "your Ramp Accounting Settings.",
    "Closed accounting period": "This accounting period is closed in NetSuite. Update the dates "
                                "or open this accounting period and try syncing again.",
    "Required field missing": "Please enter value(s) for: Department",
    "Inactive vendor": "We weren't able to sync across the following transaction, as it appears "
                       "the account (1482) you chose is not a valid selection in NetSuite.",
    "Account not in subsidiary": "Invalid account reference key 6310 for subsidiary NW CA",
    "Unauthorized user": "Unauthorized user",
    "PO already fully billed": "This bill is matched to purchase order lines that have already "
                               "been fully billed: PO-2231 line 2",
    "Bill already paid": "Your bill payment couldn't be synced because the bill is already "
                         "marked as paid in NetSuite",
}
AI_EXAMPLES = {
    "Reworded: duplicate vendor (AI)": "Vendor could not be created in NetSuite because another "
                                       "vendor record already has this name.",
    "Reworded: missing attachment (AI)": "NetSuite rejected the Vendor Bill: an invoice "
                                         "attachment is required before this bill can be saved.",
}
# Shown when neither a rule nor the AI recognizes an error. Saying so beats guessing.
UNKNOWN_MSG = ("Sync Doctor doesn't recognize this error. No rule matches it, and it won't "
               "guess. Contact Ramp support with the raw error.")

st.title("Sync Doctor :gray[for Ramp]")
st.markdown("For Ramp customers who sync to NetSuite. Sync Doctor turns a batch of failed "
            "Ramp syncs into a short list of fixes, ranked by how many failures each one "
            "clears, with the person who owns each fix.")
st.caption("Independent project, not affiliated with Ramp. Sample data is synthetic.")


@st.cache_resource
def get_catalog():
    return load_catalog()


catalog = get_catalog()


def ai_enabled() -> bool:
    try:
        return bool(st.secrets.get("ANTHROPIC_API_KEY"))
    except Exception:
        return False


class AIFailed(Exception):
    """Carries a failed AI result out of the cached function without caching it."""
    def __init__(self, match):
        super().__init__(match.note)
        self.match = match


@st.cache_data(show_spinner=False)
def ai_classify(raw_error: str):
    """Cached, so the same error never costs twice."""
    m = make_classifier(catalog, st.secrets["ANTHROPIC_API_KEY"])(raw_error)
    if m.method == "ai_failed":
        raise AIFailed(m)  # cache_data never stores a raised result, so the next try is fresh
    return m


def capped_classify(raw_error: str):
    used = st.session_state.get("ai_calls", 0)
    if used >= AI_LIMIT:
        return None  # shows as unrecognized
    st.session_state["ai_calls"] = used + 1
    try:
        return ai_classify(raw_error)
    except AIFailed as e:
        return e.match  # shows as unrecognized, this time only


classify = capped_classify if ai_enabled() else None
examples = EXAMPLES | AI_EXAMPLES if classify else EXAMPLES


def read_csv(source) -> pd.DataFrame:
    # Text in, like the engine: account "0610" stays "0610", and blanks are "" not NaN.
    return pd.read_csv(source, dtype=str).fillna("")


def keep_expected(df: pd.DataFrame):
    """Keep only the columns the engine reads. An uploaded 'owner' or 'id' column
    would otherwise collide with catalog columns when the two are merged."""
    ignored = [c for c in df.columns if c not in EXPECTED]
    # Missing optional columns become blank; grouping reads 'vendor', for one.
    return df.reindex(columns=EXPECTED, fill_value=""), ignored



# ---------- Rendering ----------

def owner_md(owner) -> str:
    if not isinstance(owner, str) or not owner:
        return ""
    return f":{OWNER_COLORS.get(owner, 'gray')}[**{owner}**]"


def show_ai_note(reasons):
    # The AI's confidence didn't separate right from wrong in testing
    # (docs/ai_validation.md), so show its reasoning instead of a score.
    st.badge("AI suggestion", icon=":material/lightbulb:", color="gray")
    st.caption("No rule matched, so the AI picked the closest known cause. Check it before acting.")
    for reason in reasons:
        st.caption(f"AI's reason: {reason}")


def show_fix(row):
    """The cause, numbered steps (or the fallback line), and the help-article button."""
    cause, *body = card_text(row)
    st.write(cause)
    st.markdown("\n".join(body))
    st.link_button("Open Ramp's help article", row["ramp_url"], icon=":material/open_in_new:")


def fix_card(row, ai_reasons=None):
    """One diagnosis. ai_reasons is set only for AI matches, which are suggestions, not answers."""
    with st.container(border=True):
        if not isinstance(row.get("cause"), str):
            st.warning(UNKNOWN_MSG)
            return
        if ai_reasons is not None:
            show_ai_note(ai_reasons)
        st.markdown(f"#### {row['category']}")
        st.markdown(f"Owner: {owner_md(row['owner'])}")
        show_fix(row)


def fix_table(groups):
    """One row per fix, ranked. Rule-based fixes are numbered; AI suggestions and
    unrecognized errors are marked instead, and grouping already ranks them last."""
    rows, rank = [], 0
    for g in groups.to_dict("records"):
        if g["catalog_id"] == "UNRECOGNIZED":
            mark, problem, detail, owner = "?", "Not recognized", "", "Ramp support"
        else:
            if not g["suggested"]:
                rank += 1
            mark = "AI" if g["suggested"] else str(rank)
            problem = g["category"] + (" (AI suggestion)" if g["suggested"] else "")
            detail, owner = g["label"], g["owner"]
        rows.append({"#": mark, "Problem": problem, "Detail": detail, "Owner": owner,
                     "Failures": int(g["failures"]), "Dollars": round(float(g["dollars"]))})
    return pd.DataFrame(rows)


def show_groups(groups, key, preflight_mode=False):
    """The ranked fix table, then the steps for every fix, or only for the rows the user selects."""
    word = "Would fail" if preflight_mode else "Failures"
    table = fix_table(groups)
    event = st.dataframe(
        table, hide_index=True, width="stretch", key=key,
        on_select="rerun", selection_mode="multi-row",
        column_config={
            "#": st.column_config.TextColumn(width=36),
            "Detail": st.column_config.TextColumn(width=150),
            "Failures": st.column_config.NumberColumn(word, width=80),
            "Dollars": st.column_config.NumberColumn(format="localized", width=90),
        })
    picked = sorted(event.selection.rows)
    if picked:
        n = len(picked)
        st.caption(f"Showing the {n} selected fix{'es' if n > 1 else ''}. "
                   "Clear the checkboxes to see every fix.")
    else:
        picked = list(range(len(groups)))
        st.caption("Steps for every fix, in ranked order. Check rows in the table to show only those.")
    for i in picked:
        fix_detail(groups.iloc[i], table["#"].iloc[i], preflight_mode)


def fix_detail(g, mark, preflight_mode):
    """One fix: owner, count, cause, steps, help link, and the affected IDs."""
    unknown = g["catalog_id"] == "UNRECOGNIZED"
    with st.container(border=True):
        if unknown:
            title = "Not recognized"
        else:
            title = f"{g['category']}: {g['label']}" if g["label"] else g["category"]
            if mark.isdigit():
                title = f"{mark}. {title}"
        st.markdown(f"#### {title}")
        if unknown:
            st.warning(UNKNOWN_MSG)
        else:
            if g["suggested"]:
                show_ai_note(g["notes"])
            verb = "would fail" if preflight_mode else "failed"
            st.markdown(f"Owner: {owner_md(g['owner'])} · "
                        f"{int(g['failures'])} {verb} (${g['dollars']:,.0f})")
            show_fix(g)
        ids = list(g["object_ids"])
        more = f", and {len(ids) - 10} more" if len(ids) > 10 else ""
        st.caption("Affected: " + ", ".join(ids[:10]) + more)


def load_sample():
    st.session_state["batch"] = (read_csv(SAMPLE_PATH), "the Northwind Labs sample")


def load_upload():
    f = st.session_state.get("upload")
    if f is not None:
        st.session_state["batch"] = (read_csv(f), f.name)


def fill_example():
    choice = st.session_state.get("example")
    if choice:
        st.session_state["raw"] = examples[choice]


# ---------- Page ----------

tab_batch, tab_pre, tab_one = st.tabs(["Batch triage", "Pre-flight", "Diagnose one error"],
                                      key="view", bind="query-params")

with tab_batch:
    if "batch" not in st.session_state:
        # Clean start: one sentence and one obvious first step.
        st.write("Upload a CSV of failed Ramp syncs, or try the sample: Northwind Labs, a "
                 "fictional Ramp customer with 60 failed NetSuite syncs at month-end.")
        st.button("Try the Northwind sample", type="primary", on_click=load_sample)
        st.file_uploader("Or upload your own CSV (needs object_id, amount, and raw_error)",
                         type="csv", key="upload", on_change=load_upload)
    else:
        df, source = st.session_state["batch"]
        missing = REQUIRED - set(df.columns)
        if missing:
            st.error(f"Your CSV is missing these columns: {', '.join(sorted(missing))}")
        else:
            df, ignored = keep_expected(df)
            if ignored:
                st.info(f"Ignored columns Sync Doctor doesn't use: {', '.join(ignored)}")
            groups = root_causes(triage(df, catalog, classify=classify))
            total, top = int(groups["failures"].sum()), groups.iloc[0]
            st.subheader(f"{total} failed syncs come down to {len(groups)} fixes.")
            line = f"From {source}. ${groups['dollars'].sum():,.0f} of spend is blocked."
            if top["catalog_id"] != "UNRECOGNIZED" and not top["suggested"] and len(groups) > 1:
                line += (f" Fix #1 alone clears {int(top['failures'])} of them "
                         f"({round(100 * top['failures'] / total)}%).")
            st.write(line)
            show_groups(groups, key="batch_table")
            with st.expander(f"Without Sync Doctor: {len(df)} separate errors, one at a time"):
                st.dataframe(df[["object_id", "object_type", "vendor", "amount", "raw_error"]],
                             hide_index=True, width="stretch")
        st.button("Start over", on_click=lambda: st.session_state.pop("batch", None))

with tab_pre:
    if not st.session_state.get("pre"):
        st.write("Pre-flight checks next month's Ramp spend against the NetSuite setup and "
                 "finds what will fail before anything syncs from Ramp.")
        st.button("Check Northwind's December spend", type="primary",
                  on_click=lambda: st.session_state.update(pre=True))
    else:
        northwind = load_northwind()
        issues = preflight(**northwind, catalog=catalog)
        if issues.empty:
            st.success("No problems found. Safe to sync.")
        else:
            groups = root_causes(issues)
            n, checked = int(groups["failures"].sum()), len(northwind["spend"])
            st.subheader(f"{n} of {checked} transactions will fail when they sync.")
            st.write(f"${groups['dollars'].sum():,.0f} at risk. Fix these {len(groups)} problems "
                     "first and the sync goes through.")
            show_groups(groups, key="pre_table", preflight_mode=True)
        st.button("Start over", key="pre_reset",
                  on_click=lambda: st.session_state.update(pre=False))

with tab_one:
    st.pills("Try an example", list(examples), key="example", on_change=fill_example)
    raw = st.text_area("Or paste a NetSuite sync error from Ramp", key="raw")
    if st.button("Diagnose", type="primary") and raw.strip():
        one = triage(pd.DataFrame([{"object_id": "pasted", "amount": 0.0,
                                    "raw_error": raw}]),
                     catalog, classify=classify).iloc[0]
        is_ai = one["method"] == "ai" and isinstance(one.get("cause"), str)
        fix_card(one, ai_reasons=[one["note"]] if is_ai else None)

# ---------- Footer ----------

st.divider()
st.caption("**Built by Parham Hajzavar** · "
           "[Source on GitHub](https://github.com/pzavar/sync-doctor)")
st.caption("Independent project, not affiliated with or endorsed by Ramp or Oracle NetSuite. "
           "Ramp and NetSuite are trademarks of their owners.")
st.caption("**Your data:** uploaded CSVs are processed in memory for your session and not saved. "
           "Errors that no rule matches are sent to Anthropic's API for a suggestion. "
           "Don't upload real customer data.")
st.caption("Provided as is, for demonstration only. Not accounting advice.")
