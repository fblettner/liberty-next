"""Notifications — an inbox table, a dispatcher with portal / email / action channels, the
``/api/notifications`` routes (:mod:`liberty.web.notifications`). Rules that fire on screen and job
events come on top (``notifications.toml``); this package is the delivery layer."""

from __future__ import annotations

from liberty.notify.dispatcher import CHANNELS, ActionTarget, DispatchReport, Dispatcher, Message, Recipient, render
from liberty.notify.rules import NoticeSource, NotificationRule, NotificationsFile, load_notification_rules, parse_notification_rules
from liberty.notify.store import Notification, NotificationStore

__all__ = [
    "CHANNELS",
    "ActionTarget",
    "DispatchReport",
    "Dispatcher",
    "Message",
    "NoticeSource",
    "Notification",
    "NotificationRule",
    "NotificationStore",
    "NotificationsFile",
    "load_notification_rules",
    "parse_notification_rules",
    "Recipient",
    "render",
]
