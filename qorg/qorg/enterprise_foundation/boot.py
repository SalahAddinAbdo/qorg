from __future__ import annotations

from qorg.qorg.attachment_policy.settings import force_public_attachments_enabled
from qorg.qorg.enterprise_foundation.model_policy_engine import active_action_policies
from qorg.qorg.enterprise_foundation.policy_enforcement import get_policy_map


def extend_bootinfo(bootinfo):
    bootinfo.qorg_model_policies = get_policy_map()
    bootinfo.qorg_action_policies = active_action_policies()
    bootinfo.qorg_force_public_attachments = force_public_attachments_enabled()
