\set ON_ERROR_STOP on
\pset format unaligned
\pset tuples_only on
SELECT jsonb_build_array(export_term(:term_id,:start,:stop,:n,:features));
