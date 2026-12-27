-- Aggregate-only access for the web role. Underlying records stay owner-only.
CREATE VIEW public.source_intake_counts WITH (security_barrier=true) AS
SELECT
    (SELECT count(*) FROM public.source_intakes) AS source_intakes,
    (SELECT coalesce(sum(row_count),0) FROM public.source_intakes) AS source_rows,
    (SELECT count(*) FROM public.source_candidates) AS source_candidates,
    (SELECT count(*) FROM public.source_candidate_links) AS reviewed_source_links;
REVOKE ALL ON public.source_intake_counts FROM PUBLIC;
INSERT INTO schema_migrations(version) VALUES(33);
