"""Task 18 (PQ-18) - Who may see what in the KPI explorer.

Users and roles come from the kit file 05_Starter/demo_users.csv (ADMIN, HR, MANAGER, EXECUTIVE). The department or
team a demo user belongs to is in config/demo_user_scope.csv. The access rules themselves are data, in the metric
view metrics.t18_role_access (sql/t18_explorer.sql), so the app, the docs and the tests read one list.

Visitors who are not signed in are GUESTS and get the EXECUTIVE view: company level only.

This module has no Streamlit code, so tests/test_privacy.py can check every rule without a browser.
"""
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from pipeline.config import ROOT

USERS_FILE = ROOT / "05_Starter" / "demo_users.csv"
SCOPE_FILE = ROOT / "config" / "demo_user_scope.csv"
LEVELS = ["Company", "Department", "Team"]


@dataclass(frozen=True)
class User:
    username: str
    role: str                 # ADMIN | HR | MANAGER | EXECUTIVE | GUEST
    sees: str
    department_id: str = ""
    team_id: str = ""

    @property
    def access_role(self) -> str:
        return "EXECUTIVE" if self.role == "GUEST" else self.role


GUEST = User("guest", "GUEST", "Company-level KPIs only (sign in for more)")


def load_users(users_file: Path = USERS_FILE, scope_file: Path = SCOPE_FILE) -> dict:
    users = pd.read_csv(users_file, dtype=str).fillna("")
    scope = pd.read_csv(scope_file, dtype=str).fillna("") if scope_file.exists() else pd.DataFrame(columns=["username"])
    users = users.merge(scope, on="username", how="left").fillna("")
    return {r.username: User(r.username, r.role.upper(), r.sees, getattr(r, "department_id", ""), getattr(r, "team_id", ""))
            for r in users.itertuples()}


def allowed_levels(user: User, family: str, access: pd.DataFrame) -> list:
    rows = access[(access.role == user.access_role) & (access.family == family)]
    return [lvl for lvl in LEVELS if lvl in set(rows.level)]


def scope_of(user: User, family: str, level: str, access: pd.DataFrame) -> str:
    row = access[(access.role == user.access_role) & (access.family == family) & (access.level == level)]
    return row.scope.iloc[0] if len(row) else ""


def allowed_metrics(user: User, metrics: pd.DataFrame, access: pd.DataFrame) -> pd.DataFrame:
    fams = set(access[access.role == user.access_role].family)
    return metrics[metrics.family.isin(fams)].sort_values("sort_order")


def visible_rows(df: pd.DataFrame, user: User, family: str, access: pd.DataFrame) -> pd.DataFrame:
    """Keep only the explorer rows this user may see. Applied to the data BEFORE anything is drawn."""
    keep = pd.Series(False, index=df.index)
    for level in allowed_levels(user, family, access):
        scope = scope_of(user, family, level, access)
        m = df.level == level
        if scope == "own department":
            m &= df.department_id == user.department_id
        elif scope == "own team":
            m &= df.team_key == user.team_id
        elif scope != "all":
            m &= False
        keep |= m
    return df[keep]
