import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import {
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Pencil,
  Plus,
  Trash2
} from "lucide-react";

const API = "http://127.0.0.1:8000";
const TASK_TYPES = [
  ["watering", "Watering"],
  ["fertilizing", "Fertilizing"],
  ["pruning", "Pruning"],
  ["inspection", "Inspection"],
  ["disease_prevention", "Disease prevention"],
  ["other", "Other"]
];
const EMPTY_FORM = {
  title: "",
  crop: "",
  task_type: "inspection",
  due_at_utc: "",
  description: ""
};

function localDateKey(date) {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0")
  ].join("-");
}

function dateInputValue(value) {
  const date = value ? new Date(value) : new Date();
  if (!Number.isFinite(date.getTime())) return "";
  const localDate = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return localDate.toISOString().slice(0, 16);
}

function getTaskLabel(type) {
  return TASK_TYPES.find(([value]) => value === type)?.[1] || "Other";
}

function getWeekStart(date) {
  const start = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  start.setDate(start.getDate() - start.getDay());
  return start;
}

function CalendarTask({ task, onToggle, onEdit, onDelete }) {
  return (
    <article className={`care-task ${task.completed ? "is-complete" : ""}`}>
      <button
        className="care-task-check"
        type="button"
        aria-label={`${task.completed ? "Reopen" : "Complete"} ${task.title}`}
        aria-pressed={task.completed}
        onClick={() => onToggle(task)}
      >
        {task.completed && <Check size={15} aria-hidden="true" />}
      </button>
      <div className="care-task-content">
        <strong>{task.title}</strong>
        <span>
          {getTaskLabel(task.task_type)}
          {task.crop ? ` · ${task.crop}` : ""}
        </span>
        {task.description && <p>{task.description}</p>}
      </div>
      <div className="care-task-actions">
        <button type="button" aria-label={`Edit ${task.title}`} onClick={() => onEdit(task)}>
          <Pencil size={15} />
        </button>
        <button type="button" aria-label={`Delete ${task.title}`} onClick={() => onDelete(task)}>
          <Trash2 size={15} />
        </button>
      </div>
    </article>
  );
}

export default function CropCareCalendar() {
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [view, setView] = useState("month");
  const [focusDate, setFocusDate] = useState(() => new Date());
  const [clock, setClock] = useState(() => new Date());
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    const fetchTasks = async () => {
      try {
        const response = await axios.get(`${API}/api/care-tasks`);
        if (active) {
          setTasks(Array.isArray(response.data.tasks) ? response.data.tasks : []);
        }
      } catch (requestError) {
        if (active) {
          setError(
            requestError.response?.data?.detail ||
              "Unable to load saved care tasks. Check that the backend is running and migrated."
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    fetchTasks();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setClock(new Date()), 60000);
    return () => window.clearInterval(timer);
  }, []);

  const sortedTasks = useMemo(
    () =>
      [...tasks].sort(
        (a, b) => new Date(a.due_at_utc) - new Date(b.due_at_utc)
      ),
    [tasks]
  );
  const todayKey = localDateKey(clock);
  const visibleDates = useMemo(() => {
    if (view === "week") {
      const start = getWeekStart(focusDate);
      return Array.from({ length: 7 }, (_, index) => {
        const date = new Date(start);
        date.setDate(start.getDate() + index);
        return date;
      });
    }

    const firstOfMonth = new Date(
      focusDate.getFullYear(),
      focusDate.getMonth(),
      1
    );
    const start = getWeekStart(firstOfMonth);
    return Array.from({ length: 42 }, (_, index) => {
      const date = new Date(start);
      date.setDate(start.getDate() + index);
      return date;
    });
  }, [focusDate, view]);

  const upcomingTasks = sortedTasks.filter(
    (task) => !task.completed && new Date(task.due_at_utc).getTime() >= clock.getTime()
  );
  const overdueTasks = sortedTasks.filter(
    (task) => !task.completed && new Date(task.due_at_utc).getTime() < clock.getTime()
  );

  const startNewTask = () =>
    setForm({ ...EMPTY_FORM, due_at_utc: dateInputValue(null) });

  const editTask = (task) =>
    setForm({ ...task, due_at_utc: dateInputValue(task.due_at_utc) });

  const saveTask = async (event) => {
    event.preventDefault();
    const dueDate = new Date(form.due_at_utc);
    if (!form.due_at_utc || !Number.isFinite(dueDate.getTime())) {
      setError("Choose a valid date and time for this task.");
      return;
    }
    setSaving(true);
    setError("");
    setMessage("");
    const payload = {
      title: form.title.trim(),
      crop: form.crop.trim(),
      task_type: form.task_type,
      due_at_utc: dueDate.toISOString(),
      description: form.description.trim()
    };

    try {
      const response = form.id
        ? await axios.patch(`${API}/api/care-tasks/${form.id}`, payload)
        : await axios.post(`${API}/api/care-tasks`, payload);
      setTasks((current) => {
        const remaining = current.filter(
          (task) => task.id !== response.data.task.id
        );
        return [...remaining, response.data.task];
      });
      setForm(null);
      setMessage(form.id ? "Care task updated." : "Care task added.");
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Unable to save the care task."
      );
    } finally {
      setSaving(false);
    }
  };

  const toggleTask = async (task) => {
    setError("");
    try {
      const response = await axios.patch(`${API}/api/care-tasks/${task.id}`, {
        completed: !task.completed
      });
      setTasks((current) =>
        current.map((item) =>
          item.id === task.id ? response.data.task : item
        )
      );
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Unable to update the task status."
      );
    }
  };

  const deleteTask = async (task) => {
    if (!window.confirm(`Delete “${task.title}”?`)) return;
    setError("");
    try {
      await axios.delete(`${API}/api/care-tasks/${task.id}`);
      setTasks((current) => current.filter((item) => item.id !== task.id));
      setMessage("Care task deleted.");
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Unable to delete the care task."
      );
    }
  };

  const moveFocus = (amount) => {
    const next =
      view === "week"
        ? new Date(focusDate)
        : new Date(focusDate.getFullYear(), focusDate.getMonth() + amount, 1);
    if (view === "week") next.setDate(next.getDate() + amount * 7);
    setFocusDate(next);
  };

  const tasksForDate = (date) => {
    const key = localDateKey(date);
    return sortedTasks.filter(
      (task) => localDateKey(new Date(task.due_at_utc)) === key
    );
  };

  const visibleTaskCount = visibleDates.reduce(
    (count, date) => count + tasksForDate(date).length,
    0
  );

  return (
    <>
      <section className="page-heading">
        <div className="eyebrow"><span /> PLANNED PLANT CARE</div>
        <h1>Crop Care <span>Calendar</span></h1>
        <p>
          Add and manage your own care tasks. CropCare AI does not generate
          automatic agricultural schedules.
        </p>
      </section>

      {error && <div className="error-message" role="alert">{error}</div>}
      {message && <div className="quality-message quality-good" role="status">{message}</div>}

      <section className="care-calendar-summary">
        <article className="panel">
          <span>Upcoming tasks</span><strong>{upcomingTasks.length}</strong>
        </article>
        <article className="panel">
          <span>Overdue tasks</span><strong>{overdueTasks.length}</strong>
        </article>
        <article className="panel">
          <span>Completed tasks</span>
          <strong>{tasks.filter((task) => task.completed).length}</strong>
        </article>
      </section>

      <section className="panel care-calendar-panel">
        <div className="care-calendar-toolbar">
          <div className="care-calendar-date-controls">
            <button type="button" aria-label="Previous period" onClick={() => moveFocus(-1)}>
              <ChevronLeft size={18} />
            </button>
            <h2>
              {view === "month"
                ? focusDate.toLocaleDateString(undefined, {
                    month: "long",
                    year: "numeric"
                  })
                : `${visibleDates[0]?.toLocaleDateString()} – ${visibleDates[6]?.toLocaleDateString()}`}
            </h2>
            <button type="button" aria-label="Next period" onClick={() => moveFocus(1)}>
              <ChevronRight size={18} />
            </button>
          </div>
          <div className="care-calendar-view-switch" role="group" aria-label="Calendar view">
            <button
              type="button"
              className={view === "month" ? "active" : ""}
              aria-pressed={view === "month"}
              onClick={() => setView("month")}
            >
              Month
            </button>
            <button
              type="button"
              className={view === "week" ? "active" : ""}
              aria-pressed={view === "week"}
              onClick={() => setView("week")}
            >
              Week
            </button>
          </div>
          <button className="primary-button care-add-task" type="button" onClick={startNewTask}>
            <Plus size={17} /> Add task
          </button>
        </div>

        <div className={`care-calendar-grid ${view === "week" ? "is-week" : ""}`}>
          {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((day) => (
            <div className="care-calendar-weekday" key={day}>{day}</div>
          ))}
          {visibleDates.map((date) => {
            const dateKey = localDateKey(date);
            return (
              <div
                className={[
                  "care-calendar-day",
                  date.getMonth() !== focusDate.getMonth() && view === "month"
                    ? "outside-month"
                    : "",
                  dateKey === todayKey ? "is-today" : ""
                ].filter(Boolean).join(" ")}
                key={dateKey}
              >
                <span className="care-calendar-day-number">{date.getDate()}</span>
                <div className="care-calendar-day-tasks">
                  {tasksForDate(date).slice(0, 3).map((task) => (
                    <button
                      type="button"
                      key={task.id}
                      className={`care-calendar-event ${task.completed ? "is-complete" : ""}`}
                      title={`${task.title}${task.crop ? ` · ${task.crop}` : ""}`}
                      onClick={() => editTask(task)}
                    >
                      {task.title}
                    </button>
                  ))}
                  {tasksForDate(date).length > 3 && (
                    <span className="care-calendar-more">
                      +{tasksForDate(date).length - 3} more
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        {!loading && visibleTaskCount === 0 && (
          <p className="care-calendar-empty">
            No tasks are scheduled in this {view}. Use “Add task” to create one.
          </p>
        )}
      </section>

      {form && (
        <section className="panel care-task-editor">
          <div className="panel-heading">
            <div>
              <h2>{form.id ? "Edit care task" : "Add care task"}</h2>
              <p>Choose the task and schedule it for your crop.</p>
            </div>
            <CalendarDays size={20} aria-hidden="true" />
          </div>
          <form onSubmit={saveTask}>
            <label>
              Task title
              <input
                className="plant-input"
                maxLength={120}
                value={form.title}
                onChange={(event) => setForm({ ...form, title: event.target.value })}
                required
              />
            </label>
            <label>
              Crop (optional)
              <input
                className="plant-input"
                maxLength={100}
                value={form.crop}
                onChange={(event) => setForm({ ...form, crop: event.target.value })}
              />
            </label>
            <label>
              Activity
              <select
                className="plant-input"
                value={form.task_type}
                onChange={(event) => setForm({ ...form, task_type: event.target.value })}
              >
                {TASK_TYPES.map(([value, label]) => (
                  <option value={value} key={value}>{label}</option>
                ))}
              </select>
            </label>
            <label>
              Date and time
              <input
                className="plant-input"
                type="datetime-local"
                value={form.due_at_utc}
                onChange={(event) => setForm({ ...form, due_at_utc: event.target.value })}
                required
              />
            </label>
            <label className="care-task-description">
              Description
              <textarea
                className="plant-input"
                maxLength={2000}
                rows={3}
                value={form.description}
                onChange={(event) => setForm({ ...form, description: event.target.value })}
              />
            </label>
            <div className="care-task-form-actions">
              <button className="primary-button" type="submit" disabled={saving}>
                {saving ? "Saving…" : form.id ? "Save changes" : "Add task"}
              </button>
              <button className="outline-button" type="button" onClick={() => setForm(null)}>
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="care-task-lists">
        <article className="panel">
          <h2><Clock3 size={18} /> Upcoming and overdue</h2>
          {loading ? (
            <p role="status">Loading saved tasks…</p>
          ) : sortedTasks.filter((task) => !task.completed).length ? (
            sortedTasks.filter((task) => !task.completed).map((task) => (
              <div key={task.id} className="care-task-list-item">
                <span className={new Date(task.due_at_utc).getTime() < clock.getTime() ? "is-overdue" : ""}>
                  {new Date(task.due_at_utc).toLocaleString()}
                </span>
                <CalendarTask
                  task={task}
                  onToggle={toggleTask}
                  onEdit={editTask}
                  onDelete={deleteTask}
                />
              </div>
            ))
          ) : (
            <p className="care-calendar-empty">No pending care tasks.</p>
          )}
        </article>
        <article className="panel">
          <h2><Check size={18} /> Completed</h2>
          {sortedTasks.filter((task) => task.completed).length ? (
            sortedTasks.filter((task) => task.completed).map((task) => (
              <CalendarTask
                key={task.id}
                task={task}
                onToggle={toggleTask}
                onEdit={editTask}
                onDelete={deleteTask}
              />
            ))
          ) : (
            <p className="care-calendar-empty">Completed tasks will appear here.</p>
          )}
        </article>
      </section>
    </>
  );
}
