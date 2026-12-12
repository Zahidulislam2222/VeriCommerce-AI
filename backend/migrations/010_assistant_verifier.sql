-- Daily count and reported cost of paid answer checks, so a cap holds across every API process.
CREATE TABLE assistant_verifier_usage (
    day date PRIMARY KEY,
    checks integer NOT NULL DEFAULT 0 CHECK (checks >= 0),
    cost_microusd bigint NOT NULL DEFAULT 0 CHECK (cost_microusd >= 0)
);
