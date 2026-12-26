"""Relasi n-m slide 22: Obligation-Risk dan Control-Evidence."""
from alembic import op

revision = "021_many_to_many"
down_revision = "020_ppt_gaps"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE compliance.obligation_risk_map (
        obligation_id uuid REFERENCES compliance.obligation(id), risk_id uuid REFERENCES compliance.risk(id),
        PRIMARY KEY (obligation_id, risk_id))""")
    op.execute("""CREATE TABLE compliance.control_evidence_map (
        control_id uuid REFERENCES compliance.control(id), evidence_id uuid REFERENCES compliance.evidence(id),
        PRIMARY KEY (control_id, evidence_id))""")


def downgrade() -> None:
    op.execute("DROP TABLE compliance.control_evidence_map")
    op.execute("DROP TABLE compliance.obligation_risk_map")