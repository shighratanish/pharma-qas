"""Streamlit views for the validated quality workspace."""

from collections import Counter

import pandas as pd
import streamlit as st

from src import dashboard as dash
from src.ai_client import AIUnavailable
from src.ai_reasoning import analyze_incident, assess_batch
from src.assistant import answer, batch_search_terms

PAGES = ["Manufacturing Overview", "Batch Investigation", "Manufacturing Logs",
         "Visual Quality Inspection", "AI Quality Assistant", "Data Management and Configuration"]


def metrics(values, n=5):
    items = list(values.items())
    for offset in range(0, len(items), n):
        group = items[offset:offset+n]
        for column, (label, value) in zip(st.columns(len(group)), group):
            column.metric(label, value)


def overview(store):
    st.title(PAGES[0])
    st.caption(f"{store.csv_name}  ·  {store.pdf_name}")
    st.write("Recorded manufacturing results and process checks for the active dataset.")
    metrics(dash.batch_summary_cards(store.stats))
    inspected = [i for i in store.images if i.result]
    dispositions = Counter(b.assessment["final_disposition"] for b in store.batches.values() if b.assessment)
    metrics({"With process deviations": store.stats["with_deviations"],
             "Images inspected": f"{len(inspected)} / {len(store.images)}",
             "Images with defects": sum(i.defect for i in inspected) if inspected else "Pending",
             "AI assessments": f"{sum(dispositions.values())} / {len(store.batches)}",
             "AI reject / review": f"{dispositions['Reject']} / {dispositions['Manual Review']}"
             if dispositions else "Pending"})
    categories = store.categories()
    covered_logs = sum(bool(b.log) for b in store.batches.values())
    if covered_logs < len(store.batches) or store.unmatched_logs:
        st.warning(f"{len(store.batches) - covered_logs} batches have no matched log. "
                   f"{len(store.unmatched_logs)} PDF entries have no matching CSV batch. Review the Manufacturing Logs page.")
    if len(inspected) < len(store.images):
        st.info(f"{len(store.images) - len(inspected)} image inspections are pending or unavailable. "
                "Open Visual Quality Inspection to review status and run additional inspections.")
    st.subheader("Manufacturing insights")
    frequencies = store.stats["frequencies"]
    top = max(frequencies.values())
    leaders = ", ".join(parameter for parameter, count in frequencies.items() if count == top)
    if top:
        st.write(f"Most frequent process deviation ({top} batches) · {leaders}")
    else:
        st.write("Every batch fell within the configured process ranges.")
    st.write(f"{store.stats['multiple_deviations']} batches with multiple deviations · "
             f"{store.stats['discrepancies']} discrepancies between recorded results and process checks")
    if top:
        st.caption(f"Investigation priority · Review {leaders} deviations against the matched incident logs and SOPs.")
    if categories:
        peak = max(categories.values())
        st.write("Most common available incident categories · " +
                 ", ".join(f"{name} ({count})" for name, count in categories.items() if count == peak))
    view = st.radio("Chart group", ["Process performance", "Incident and inspection results", "Parameter statistics"],
                    horizontal=True)
    if view == "Process performance":
        left, right = st.columns(2)
        left.plotly_chart(dash.pass_fail_pie(store.stats), use_container_width=True)
        right.plotly_chart(dash.counts_chart(frequencies, "Process deviation frequency"), use_container_width=True)
        parameter = st.selectbox("Parameter", list(store.ranges))
        left, right = st.columns(2)
        left.plotly_chart(dash.parameter_distribution(store.df, parameter, store.ranges[parameter],
                                                       f"{parameter} distribution"), use_container_width=True)
        right.plotly_chart(dash.parameter_trend(store.df, parameter, store.ranges[parameter]), use_container_width=True)
        st.caption("Limit lines and trend shading show the configured project range. Trends follow CSV row order.")
    elif view == "Incident and inspection results":
        st.caption(f"Matched logs {covered_logs}/{len(store.batches)} · AI incident analyses "
                   f"{sum(bool(b.incident) for b in store.batches.values())}/{covered_logs} · "
                   f"AI dispositions {sum(dispositions.values())}/{len(store.batches)}")
        plots = []
        if categories:
            plots.append(dash.failure_category_breakdown(categories))
        if inspected:
            plots.extend([
                dash.counts_chart(Counter(i.result["defect_type"] for i in inspected), "Visual inspection classes", "Images"),
                dash.counts_chart(Counter(i.result["severity"] for i in inspected), "Visual severity", "Images", dash.STATUS),
            ])
        if dispositions:
            plots.append(dash.counts_chart(dispositions, "AI disposition recommendations", colors=dash.STATUS))
        if not plots:
            st.info("No classified incidents or completed AI results are available.")
        for offset in range(0, len(plots), 2):
            for col, plot in zip(st.columns(2), plots[offset:offset+2]):
                col.plotly_chart(plot, use_container_width=True)
    else:
        st.dataframe(pd.DataFrame(store.stats["parameters"]).T, use_container_width=True)
        if len(store.df) > 1 and (store.df[list(store.ranges)].nunique() > 1).sum() > 1:
            st.plotly_chart(dash.correlation(store.df, list(store.ranges)), use_container_width=True)


def status_badge(label, value):
    colors = {"pass": "green", "fail": "red", "reject": "red", "high": "red", "normal": "green",
              "manual review": "orange", "pending": "orange", "medium": "orange", "unclear": "gray"}
    color = colors.get(value.casefold(), "gray")
    if hasattr(st, "badge"):
        st.badge(f"{label} · {value}", color=color)
    else:
        st.write(f"{label} · {value}")


def show_sop(excerpts):
    if excerpts:
        with st.expander("Internal SOP evidence"):
            for hit in excerpts:
                st.markdown(f"**{hit['source']} · passage {hit['chunk_id'] + 1}**")
                st.write(hit["text"])


def show_web(excerpts):
    if excerpts:
        with st.expander("External guidance sources"):
            for index, hit in enumerate(excerpts, 1):
                st.write(f"External source {index} · {hit['title']}")
                st.write(hit["url"])


def show_log(batch):
    if not batch.log:
        st.info("Manufacturing log evidence is unavailable for this batch.")
        return
    st.caption(f"PDF recorded result · {batch.log['result'] or 'Not stated'} · {batch.log['sections']} matched section(s)")
    st.text(batch.log["text"] or "Matched heading with no narrative.")
    if batch.classification:
        st.write(f"Incident classification · {batch.classification['category']}")
        detail = batch.classification["detail"]
        st.caption(batch.classification["basis"] + (f" · {detail}" if detail else ""))
    if batch.incident:
        result = batch.incident
        st.write(f"AI category · {result['category']}")
        status_badge("Estimated severity", result["severity"])
        fields = {"Root cause": "root_cause", "Potential impact": "impact",
                  "Severity evidence": "severity_basis", "Corrective action": "corrective_action",
                  "Preventive action": "preventive_action"}
        for label, field in fields.items():
            st.write(f"**{label}**")
            st.write(result[field])
    else:
        st.caption("AI incident summary pending")


def incident_button(batch, store, client, retrieve, enabled, key):
    if not batch.log or not batch.log["text"] or batch.incident:
        return
    if st.button("Generate AI incident summary", key=f"incident_{key}", disabled=not enabled):
        with st.spinner("Reviewing the matched manufacturing narrative"):
            excerpts, notice = retrieve(batch_search_terms(batch))
            if notice:
                st.warning(notice)
            try:
                batch.incident = analyze_incident(client, batch.compact(detail=0.8), excerpts)
                batch.sop = excerpts
                batch.assessment = None
                batch.external = []
            except AIUnavailable as exc:
                st.warning(str(exc))
            else:
                st.rerun()


def show_image(image, expanded=True):
    with st.expander(image.name, expanded=expanded):
        left, right = st.columns([1, 2])
        left.image(image.data, caption=image.name, use_container_width=True)
        with right:
            st.write(f"Batch · {image.batch or 'Unassigned'}")
            result = image.result
            product = image.spec.get("Product Type") or (result or {}).get("product_type") or "Unspecified"
            st.write(f"Product · {product}")
            table = [{"Characteristic": key, "Expected": image.spec.get(f"Expected {key}") or "Unspecified",
                      "Observed": (result or {}).get(f"observed_{key.lower()}", "Pending"),
                      "Mismatch": (result or {}).get(f"{key.lower()}_mismatch", "Pending")}
                     for key in ("Color", "Shape")]
            st.dataframe(table, hide_index=True, use_container_width=True)
            if result:
                status_badge(result["defect_type"], result["severity"])
                st.write("**Visual observations**")
                st.write(result["observation"])
                st.write("**Potential quality implications**")
                st.write(result["impact"])
                st.write("**Corrective action**")
                st.write(result["recommendation"])
            elif image.error:
                st.warning(image.error)
            else:
                st.caption("Visual inspection pending")


def batch_page(session, client, retrieve, research, enabled):
    st.title(PAGES[1])
    store = session.store
    left, a, b, c, d = st.columns([1.3, 1, 1, 1, 1])
    search = left.text_input("Find a batch").strip().casefold()
    recorded = a.selectbox("Recorded result", ["All", "Pass", "Fail"])
    computed = b.selectbox("Process validation", ["All", "PASS", "FAIL"])
    deviation = c.selectbox("Parameter deviation", ["All", "Any deviation", "Multiple deviations", *store.ranges])
    disposition = d.selectbox("AI recommendation", ["All", "Pending", "Pass", "Reject", "Manual Review"])
    batches, records = [], []
    for batch in store.batches.values():
        if search not in batch.identifier.casefold() or recorded not in ("All", batch.record["Result"]):
            continue
        if computed not in ("All", batch.process["computed_status"]):
            continue
        issues = batch.process["issues"]
        active = batch.assessment["final_disposition"] if batch.assessment else "Pending"
        if disposition not in ("All", active):
            continue
        if deviation == "Any deviation" and not issues or deviation == "Multiple deviations" and len(issues) < 2:
            continue
        if deviation in store.ranges and not any(issue["parameter"] == deviation for issue in issues):
            continue
        batches.append(batch.identifier)
        records.append({"Batch": batch.identifier, "Recorded": batch.record["Result"], "Computed": batch.process["computed_status"],
                        "Deviations": len(issues), "Matched log": bool(batch.log), "Assigned images": len(batch.images),
                        "AI disposition": active})
    if not batches:
        st.info("No batches match these filters.")
        return
    st.dataframe(records, hide_index=True, height=min(350, 40 + len(records) * 35), use_container_width=True)
    choice = st.selectbox("Investigate batch", batches, key=f"investigate_{session.workspace}")
    batch = store.batches[choice]
    st.header(f"Batch {choice}")
    cols = st.columns(3)
    with cols[0]:
        status_badge("Recorded result", batch.record["Result"])
    with cols[1]:
        status_badge("Process validation", batch.process["computed_status"].title())
    with cols[2]:
        status_badge("AI disposition", batch.assessment["final_disposition"] if batch.assessment else "Pending")
    st.caption(f"Matched log {'available' if batch.log else 'unavailable'} · "
               f"{sum(bool(i.result) for i in batch.images)}/{len(batch.images)} assigned images inspected")
    if batch.process["discrepancy"]:
        st.warning("The recorded result differs from the computed process result.")
    st.subheader("Manufacturing parameters")
    by_param = {issue["parameter"]: issue for issue in batch.process["issues"]}
    rows = [{"Parameter": parameter, "Recorded value": batch.record[parameter],
             "Configured limits": f"{lo:g}–{hi:g}",
             "Deviation": (f"{by_param[parameter]['magnitude']:g} {by_param[parameter]['direction']}"
                           if parameter in by_param else "Within limits")}
            for parameter, (lo, hi) in store.ranges.items()]
    st.dataframe(rows, hide_index=True, use_container_width=True)
    st.subheader("Manufacturing narrative")
    show_log(batch)
    incident_button(batch, store, client, retrieve, enabled, f"investigate_{choice}")
    st.subheader("Assigned visual evidence")
    if not batch.images:
        st.info("Batch-specific visual evidence is unavailable.")
    for image in batch.images:
        show_image(image, expanded=False)
    st.subheader("Consolidated AI assessment")
    if batch.assessment:
        for label, field in (("Reasoning", "reasoning"), ("Evidence limitations", "limitations"),
                             ("Corrective action", "corrective_action"), ("Preventive action", "preventive_action")):
            st.write(f"**{label}**")
            st.write(batch.assessment[field])
        st.caption(f"Source records · {store.csv_name}" + (f" · {store.pdf_name}" if batch.log else ""))
    else:
        st.caption("Assessment pending")
    if st.button("Assess this batch" if not batch.assessment else "Refresh assessment", disabled=not enabled):
        with st.spinner("Combining available batch evidence"):
            excerpts, notice = retrieve(batch_search_terms(batch))
            if notice:
                st.warning(notice)
            external = []
            if research:
                try:
                    external = research("Corrective and preventive actions")
                except Exception:
                    st.warning("External research is unavailable. Assessment will use internal evidence.")
            try:
                batch.assessment = assess_batch(client, batch, excerpts, external)
                batch.sop, batch.external = excerpts, external
            except AIUnavailable as exc:
                st.warning(str(exc))
            else:
                if not notice:
                    st.rerun()
                st.success(f"Assessment saved · {batch.assessment['final_disposition']}")
    show_sop(batch.sop)
    show_web(batch.external)


def logs_page(session, client, retrieve, enabled):
    st.title(PAGES[2])
    store = session.store
    a, b, c = st.columns(3)
    keyword = a.text_input("Search identifiers and narratives").strip().casefold()
    recorded = b.selectbox("Recorded manufacturing result", ["All", "Pass", "Fail"])
    categories = sorted({batch.category for batch in store.batches.values()})
    category = c.selectbox("Incident category", ["All", *categories])
    matches = [batch for batch in store.batches.values()
               if (recorded == "All" or batch.record["Result"] == recorded)
               and (category == "All" or batch.category == category)
               and keyword in (batch.identifier + " " + (batch.log or {}).get("text", "")).casefold()]
    if not matches:
        st.info("No batch logs match these filters.")
    else:
        st.dataframe([{"Batch": batch.identifier, "CSV result": batch.record["Result"], "Category": batch.category,
                       "AI summary": "Complete" if batch.incident else "Pending" if batch.log else "Unavailable"}
                      for batch in matches], hide_index=True, height=min(315, 40 + len(matches)*35), use_container_width=True)
        lookup = {batch.identifier: batch for batch in matches}
        selected = st.selectbox("Review manufacturing log", list(lookup))
        batch = lookup[selected]
        show_log(batch)
        incident_button(batch, store, client, retrieve, enabled, f"log_{selected}")
        show_sop(batch.sop)
    if store.unmatched_logs:
        with st.expander(f"Unmatched PDF entries ({len(store.unmatched_logs)})"):
            selected = st.selectbox("Unmatched PDF batch identifier", list(store.unmatched_logs))
            st.text(store.unmatched_logs[selected]["text"])


def render_image_settings(session, image, batches, specs, key):
    st.write(image.name)
    c1, c2 = st.columns(2)
    choices = [None, *batches]
    batch = c1.selectbox("Associated batch", choices, index=choices.index(image.batch) if image.batch in choices else 0,
                         format_func=lambda value: value or "Unassigned", key=f"link_{key}")
    options = ["Unspecified", *specs, "Custom"]
    active = image.spec_source
    selected = c2.selectbox("Product specification", options,
                            index=options.index(active) if active in options else len(options)-1, key=f"spec_{key}")
    if selected == "Custom":
        fields = ["Product Type", "Expected Color", "Expected Shape", "Packaging Type"]
        custom = {field: col.text_input(field, value=image.spec.get(field, "") if active == "Custom" else "",
                                        max_chars=90, key=f"{field}_{key}").strip()
                  for col, field in zip(st.columns(len(fields)), fields)}
        spec = custom if any(custom.values()) else {}
    else:
        spec = specs.get(selected, {})
    session.update_image(image, batch, spec, selected)


def images_page(session, vision, specs, enabled):
    st.title(PAGES[3])
    store = session.store
    results = [image for image in store.images if image.result]
    metrics({"Uploaded": len(store.images), "Inspected": len(results),
             "With visible defects": sum(image.defect for image in results),
             "No apparent defect": sum(image.result["defect_type"] == "Normal" for image in results),
             "Inconclusive": sum(image.result["defect_type"] == "Unclear" for image in results)})
    if not enabled:
        st.info("Set GROQ_API_KEY in the environment to start visual inspection.")
    if results:
        left, right = st.columns(2)
        left.plotly_chart(dash.counts_chart(Counter(i.result["defect_type"] for i in results), "Inspection classes", "Images"),
                          use_container_width=True)
        right.plotly_chart(dash.counts_chart(Counter(i.result["severity"] for i in results), "Visual severity", "Images", dash.STATUS),
                           use_container_width=True)
    index = st.selectbox("Review image", list(range(len(store.images))),
                         format_func=lambda i: f"{i + 1}. {store.images[i].name}")
    image = store.images[index]
    render_image_settings(session, image, list(store.batches), specs, f"image_{session.workspace}_{index}")
    if image.result is None and st.button("Inspect selected image" if not image.error else "Retry selected inspection",
                                          type="primary", disabled=not enabled):
        with st.spinner("Inspecting selected image"):
            session.inspect(image, vision)
            st.rerun()
    pending = [i for i in store.images if i.result is None]
    if len(pending) > 1 and st.button("Inspect next pending image", disabled=not enabled):
        with st.spinner("Inspecting the next pending image"):
            next_image = next((i for i in pending if not i.error), pending[0])
            session.inspect(next_image, vision)
            if next_image.error and next_image is not image:
                st.warning(f"{next_image.name} · {next_image.error}")
            else:
                st.rerun()
    show_image(image)
    with st.expander("Image inventory"):
        st.dataframe([{"File": i.name, "Batch": i.batch or "Unassigned",
                       "Inspection": i.result["defect_type"] if i.result else "Unavailable" if i.error else "Pending"}
                      for i in store.images], hide_index=True, use_container_width=True)


def assistant_page(session, client, retrieve, research):
    st.title(PAGES[4])
    store = session.store
    if session.chat:
        st.button("Clear conversation", on_click=session.clear_chat)
    for query, reply in session.chat:
        with st.chat_message("user"):
            st.write(query)
        with st.chat_message("assistant"):
            show_reply(reply)
    example = next(iter(store.batches))
    suggestions = ["Summarise manufacturing quality", f"Tell me about Batch {example}", "What defects were detected in the uploaded images?"]
    selected = None
    if not session.chat:
        for column, prompt in zip(st.columns(3), suggestions):
            if column.button(prompt):
                selected = prompt
    query = st.chat_input("Ask about a batch, deviation, image, or SOP", max_chars=1500) or selected
    if query:
        with st.chat_message("user"):
            st.write(query)
        with st.chat_message("assistant"):
            with st.spinner("Retrieving quality evidence"):
                reply = answer(query, store, session.focus, client, retrieve, research)
            session.chat.append((query, reply))
            session.focus = reply.batches
            show_reply(reply)
        st.rerun()


def show_reply(reply):
    st.markdown(reply.text)
    if reply.sources:
        st.caption("Sources · " + " · ".join(dict.fromkeys(reply.sources)))
    for notice in reply.notices:
        st.caption(notice)
    show_web(reply.web)
