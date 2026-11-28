-- Optional; requires server-side PostgreSQL 17 PL/Python package and superuser.
CREATE EXTENSION IF NOT EXISTS plpython3u;
CREATE OR REPLACE FUNCTION python_gaussian(center float8,sigma float8,lo float8,hi float8,n integer)
RETURNS jsonb LANGUAGE plpython3u IMMUTABLE STRICT AS $$
import json
import math
if not all(math.isfinite(v) for v in (center, sigma, lo, hi)) or sigma <= 0 or lo >= hi or not 2 <= n <= 100000:
    plpy.error('Invalid gaussian parameters, range or N')
points = []
for i in range(n):
    x = lo if i == 0 else hi if i == n-1 else lo + (hi-lo)*i/(n-1)
    z = abs((x-center)/sigma)
    mu = 0.0 if z > 38 else math.exp(-0.5*z*z)
    points.append([x, mu])
return json.dumps(points)
$$;
-- SELECT python_gaussian(22,4,0,40,41);
-- Compare with membership('gaussian','{"center":22,"sigma":4}',x).
