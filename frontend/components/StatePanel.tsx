type StateKind = "loading" | "empty" | "error" | "forbidden";

const COPY: Record<StateKind, { title: string; body: string }> = {
  loading: {
    title: "Loading",
    body: "Fetching the latest data from the platform.",
  },
  empty: {
    title: "Nothing here yet",
    body: "There are no records that match the current filters.",
  },
  error: {
    title: "Something went wrong",
    body: "We could not load this view. Try again or check the API.",
  },
  forbidden: {
    title: "Permission required",
    body: "Your account cannot access this resource. UI hiding is not authorization — contact an admin if you need access.",
  },
};

export default function StatePanel({
  kind,
  message,
  children,
}: {
  kind: StateKind;
  message?: string;
  children?: React.ReactNode;
}) {
  const copy = COPY[kind];
  return (
    <div className={`state-panel state-${kind}`} role={kind === "error" ? "alert" : "status"}>
      <strong>{copy.title}</strong>
      <p>{message ?? copy.body}</p>
      {children}
    </div>
  );
}