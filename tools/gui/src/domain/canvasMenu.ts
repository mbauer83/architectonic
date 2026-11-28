/**
 * What a canvas menu entry may lead to besides applying its commands at once (canvas stage 4): a further menu
 * ("Message from X to…" lists the lifelines), a chooser (owner OD-chooser: permitted choices first, the refused
 * ones only in a collapsed group at the bottom, each with its reason), a confirmation that counts first what goes
 * with a deletion (CC-B10), or a choice the author must make before it (CC-B11).
 *
 * Names no diagram type: each type's canvas builds these from its declaration and its own words.
 */
import type { AddEntry } from './partCommands'
import type { PartCommand } from '../ports/diagramWriteBodies'

/** One choice of a chooser: what it says, its key, the commands it makes — or, refused, why not. */
export interface ChooserOption {
  readonly label: string
  readonly key: string | null
  readonly commands: readonly PartCommand[]
  /** Why this choice is not possible here; null where it is. */
  readonly refused: string | null
  /** A line of advice beside a permitted choice (a reply that answers no call): never a refusal. */
  readonly advice: string | null
  readonly preselected: boolean
}

export interface Chooser {
  readonly title: string
  readonly options: readonly ChooserOption[]
}

/** A deletion that takes other things with it, counted before it is made (CC-B10). */
export interface Confirmation {
  readonly title: string
  /** "2 messages go with it — a message cannot have a missing end:" */
  readonly lead: string
  readonly items: readonly string[]
  /** What stays, where saying so helps ("Model Verifier stays; its other messages are kept."). */
  readonly remains: string | null
  /** The red button, named after what it does ("Delete lifeline and 2 messages"). */
  readonly action: string
  readonly commands: readonly PartCommand[]
}

/** One thing a choice is about, its name set apart: "**Artifact.artifact_id** : ArtifactId {id} — in its key". */
export interface ChoiceItem {
  readonly name: string
  readonly rest: string
}

/** One value an option is completed with ("Retype them to… ‹String›"), and the commands choosing it makes. */
export interface ChoiceValue {
  readonly label: string
  readonly commands: readonly PartCommand[]
}

/**
 * One option of a choice, said as a sentence with a line under it: its commands, or — where it needs a value — the
 * values it is completed with, the first chosen to begin with.
 */
export type ChoiceOption = { readonly label: string; readonly detail: string | null } & (
  | { readonly commands: readonly PartCommand[] }
  | { readonly values: readonly ChoiceValue[] }
)

/**
 * A deletion — or any step — that needs the author to choose (CC-B11, sketch 00·6 `00-06-choice`, `01-08-prompt`):
 * what it is about, listed; the question; the options as sentences, the first chosen to begin with; Cancel and a red
 * action named after the step. Whatever is chosen is one undo step.
 */
export interface ChoicePrompt {
  readonly title: string
  /** "3 fields on this diagram are typed by it:" */
  readonly lead: string
  readonly items: readonly ChoiceItem[]
  /** "The fields and the keys stay. What should the fields be typed by?" */
  readonly question: string
  readonly options: readonly ChoiceOption[]
  /** The red button ("Delete ArtifactId"). */
  readonly action: string
}

/** The commands an option makes, completed with the value at `value` where it takes one; none where there is none. */
export const choiceCommands = (option: ChoiceOption, value: number): readonly PartCommand[] =>
  ('commands' in option ? option.commands : option.values[value]?.commands) ?? []

/** One place that blocks a step: the stored diagram, and what in it blocks ("ChangeSet.target"). */
export interface BlockingPlace {
  readonly diagram: LinkedDiagram
  readonly detail: string
}

/**
 * A step refused because something elsewhere depends on what it takes (CC-B12, sketch 00·6 `00-06-refuse`, 01·8
 * `01-08-other`): "‹X› cannot be deleted", what blocks it with a link to each place, the alternative, Close.
 */
export interface BlockedStep {
  readonly title: string
  /** "2 other diagrams type fields by it." */
  readonly reason: string
  readonly places: readonly BlockingPlace[]
  /** "Retype those first; each name opens the diagram." */
  readonly alternative: string
}

/** A stored diagram a part links to (owner OD-ref): what opens it, and what it is called. */
export interface LinkedDiagram {
  readonly id: string
  readonly name: string
}

/** One part a form may check, and whether it is checked to begin with. */
export interface PartCheck {
  readonly id: string
  readonly label: string
  readonly checked: boolean
}

/**
 * Choosing which of the diagram's parts something covers ("Note over…" from a stem, SQ-25): the parts to check —
 * those it should cover checked to begin with. Keeping makes the commands `make` proposes for the checked ones.
 */
export interface PartsChoice {
  readonly title: string
  /** What the checked parts are, in a word ("Over"). */
  readonly partsLabel: string
  readonly parts: readonly PartCheck[]
  readonly make: (parts: readonly string[]) => readonly PartCommand[]
}

/**
 * Linking a part to another stored diagram, over some of the diagram's parts (a reference over lifelines, SQ-26):
 * the parts to check, as `PartsChoice` checks them, and a type-ahead over the stored diagrams of one type, or a new one
 * of that type named as typed, created at Save. Choosing makes the commands `make` proposes.
 */
export interface DiagramLinkForm extends Omit<PartsChoice, 'make'> {
  readonly diagramType: string
  /** What a diagram of that type is called ("sequence diagram"): "+ New sequence diagram '…'" creates one at Save. */
  readonly diagramNoun: string
  readonly current: LinkedDiagram | null
  readonly make: (parts: readonly string[], diagram: LinkedDiagram) => readonly PartCommand[]
}

/** A suggestion under a one-line entry: what it reads, a muted word beside it, and the text choosing it leaves. */
export interface EntrySuggestion {
  readonly label: string
  readonly note: string
  readonly text: string
}

/** What `Enter` makes of a one-line entry: one step, a choice between steps, or why it is not taken (kept open). */
export type EntryOutcome =
  | { readonly commands: readonly PartCommand[] }
  | { readonly choices: readonly { readonly label: string; readonly commands: readonly PartCommand[] }[] }
  | { readonly refused: string }

/**
 * A one-line entry parsed as typed (a field's `name : Type [mult]`, DT-8): suggestions for what is being typed, a
 * line of key hints, and what `Enter` makes of it. A warning may stand under the entry without refusing it.
 */
export interface LineEntry {
  readonly title: string
  readonly placeholder: string
  readonly initial: string
  /** The keys the hint line names, each with what it does ("[" "multiplicity"). */
  readonly keys: readonly { readonly key: string; readonly does: string }[]
  readonly suggest: (typed: string) => readonly EntrySuggestion[]
  readonly warn: (typed: string) => string | null
  /** Why what is typed cannot be taken, said while typing rather than on `Enter` (a multiplicity, DT-14). */
  readonly refuses?: (typed: string) => string | null
  readonly make: (typed: string) => EntryOutcome
}

/** What choosing an entry opens instead of applying commands. */
export type MenuFollow =
  | { readonly menu: { readonly heading: string; readonly entries: readonly AddEntry[]
    /** The rule codes each entry's step is judged by before one is chosen (AC-17: W049): one that would bring
     * such a finding is dimmed, saying it — and may still be chosen, as a warning never blocks. */
    readonly judgedBy?: readonly string[] } }
  | { readonly chooser: Chooser }
  | { readonly confirm: Confirmation }
  | { readonly choice: ChoicePrompt }
  | { readonly blocked: BlockedStep }
  | { readonly link: DiagramLinkForm }
  | { readonly cover: PartsChoice }
  | { readonly entry: LineEntry }

/** A chooser's choices as it shows them: the permitted ones in their order, then the refused ones, never mixed. */
export const chooserGroups = (chooser: Chooser): {
  readonly permitted: readonly ChooserOption[]
  readonly refused: readonly ChooserOption[]
} => ({
  permitted: chooser.options.filter((option) => option.refused === null),
  refused: chooser.options.filter((option) => option.refused !== null),
})

/** The choice a chooser opens on: the preselected permitted one, else the first permitted one. */
export const initialChoice = (chooser: Chooser): ChooserOption | null => {
  const { permitted } = chooserGroups(chooser)
  return permitted.find((option) => option.preselected) ?? permitted[0] ?? null
}
