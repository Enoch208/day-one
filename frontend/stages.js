export const stages = [
  {
    name: "Mentor",
    example: "Review a quickstart",
    title: "Review the plan.",
    copy: "Turn a quickstart and a goal into a plan you can approve.",
    detail:
      "Mentor records the source, the expected result, and the permissions for each step before queuing the run.",
  },
  {
    name: "Rookie",
    example: "Replay a baseline",
    title: "Run it clean.",
    copy: "Try the documented path on a fresh machine and check the result.",
    detail:
      "Rookie starts from a clean baseline, records each step, and tests a proposed repair against the original failure.",
  },
  {
    name: "Studio",
    example: "Rebuild a starter",
    title: "Take over the setup.",
    copy: "Rebuild the verified setup in a separate workspace for handoff.",
    detail:
      "Studio replays the verified plan and checks the result independently before you take over the environment.",
  },
  {
    name: "Evidence",
    title: "Inspect the proof.",
    example: "Trace a repair",
    copy: "Follow a result from its source snapshot to its independent replay.",
    detail:
      "A repair packet records the original failure, the smallest working change and the result of a fresh run.",
  },
  {
    name: "Watch",
    title: "Follow the source.",
    example: "Review documentation drift",
    copy: "Track changes to an approved quickstart after the first run.",
    detail:
      "Watch compares the current guide with the approved snapshot and returns changes to the owner for review.",
  },
];
