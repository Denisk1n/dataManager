\set ON_ERROR_STOP on
COPY (SELECT v.name AS variable_name,t.name AS term_name,t.type,p.x,p.mu
FROM fuzzy_terms t JOIN linguistic_variables v ON v.id=t.variable_id
CROSS JOIN LATERAL term_points(:term_id,:start,:stop,:n,:features) p
WHERE t.id=:term_id ORDER BY p.x) TO STDOUT WITH CSV HEADER;
