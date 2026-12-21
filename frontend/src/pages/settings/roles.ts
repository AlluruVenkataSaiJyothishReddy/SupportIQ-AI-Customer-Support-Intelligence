export const ROLES = [
  { value: "agent", label: "Agent", does: "Works on tickets and asks for refunds and cancellations." },
  { value: "reviewer", label: "Reviewer", does: "Decides cancellations, and refunds up to a set limit." },
  { value: "manager", label: "Manager", does: "Everything agents and reviewers do, with no refund limit, plus reports." },
  { value: "admin", label: "Admin", does: "Manages accounts and reads the audit log. Cannot decide refunds." },
];
