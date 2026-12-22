// IndexedDB store for non-sensitive offline course lesson packs & queued completions.
// Never stores passwords, auth tokens, quiz answer keys, or other users' records.

const DB_NAME = 'autolearn_offline_db';
const DB_VERSION = 1;
const STORE_COURSES = 'offline_courses';
const STORE_QUEUE = 'sync_queue';

function openDB() {
  return new Promise((resolve, reject) => {
    if (typeof window === 'undefined' || !window.indexedDB) {
      reject(new Error('IndexedDB unavailable'));
      return;
    }
    const req = window.indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = (e) => {
      const db = e.target.result;
      if (!db.objectStoreNames.contains(STORE_COURSES)) {
        db.createObjectStore(STORE_COURSES, { keyPath: 'key' });
      }
      if (!db.objectStoreNames.contains(STORE_QUEUE)) {
        db.createObjectStore(STORE_QUEUE, { keyPath: 'id' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error || new Error('IndexedDB open error'));
  });
}

function sanitizeCourseForOffline(course, resources) {
  return {
    course: {
      course_id: course.course_id,
      title: course.title,
      description: course.description,
      category: course.category,
      topics: course.topics || [],
    },
    resources: (resources || []).map((r) => ({
      resource_id: r.resource_id,
      course_id: r.course_id,
      topic: r.topic,
      title: r.title,
      resource_type: r.resource_type,
      content_body: r.content_body || '',
      external_url: r.external_url || '',
      difficulty: r.difficulty || 'beginner',
      language: r.language || 'English',
      accessibility_notes: r.accessibility_notes || '',
      completed: Boolean(r.completed),
    })),
    saved_at: new Date().toISOString(),
  };
}

export async function saveCoursePackOffline(userId, course, resources) {
  if (!userId || !course?.course_id) return null;
  const key = `${userId}::${course.course_id}`;
  const payload = {
    key,
    user_id: userId,
    course_id: course.course_id,
    ...sanitizeCourseForOffline(course, resources),
  };
  try {
    const db = await openDB();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_COURSES, 'readwrite');
      tx.objectStore(STORE_COURSES).put(payload);
      tx.oncomplete = resolve;
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  } catch {
    localStorage.setItem(`offline_pack_${key}`, JSON.stringify(payload));
  }
  return payload;
}

export async function getOfflineCoursePack(userId, courseId) {
  if (!userId || !courseId) return null;
  const key = `${userId}::${courseId}`;
  try {
    const db = await openDB();
    const res = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_COURSES, 'readonly');
      const req = tx.objectStore(STORE_COURSES).get(key);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => reject(req.error);
    });
    db.close();
    return res;
  } catch {
    try {
      const raw = localStorage.getItem(`offline_pack_${key}`);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }
}

export async function listOfflineCourseIds(userId) {
  if (!userId) return [];
  try {
    const db = await openDB();
    const all = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_COURSES, 'readonly');
      const req = tx.objectStore(STORE_COURSES).getAll();
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => reject(req.error);
    });
    db.close();
    return all.filter((item) => item.user_id === userId).map((item) => item.course_id);
  } catch {
    const prefix = `offline_pack_${userId}::`;
    return Object.keys(localStorage)
      .filter((k) => k.startsWith(prefix))
      .map((k) => k.slice(prefix.length));
  }
}

export async function removeOfflineCoursePack(userId, courseId) {
  if (!userId || !courseId) return;
  const key = `${userId}::${courseId}`;
  try {
    const db = await openDB();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_COURSES, 'readwrite');
      tx.objectStore(STORE_COURSES).delete(key);
      tx.oncomplete = resolve;
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  } catch {
    localStorage.removeItem(`offline_pack_${key}`);
  }
}

export async function markOfflineResourceCompletedLocally(userId, courseId, resourceId) {
  const pack = await getOfflineCoursePack(userId, courseId);
  if (pack && Array.isArray(pack.resources)) {
    pack.resources = pack.resources.map((r) =>
      r.resource_id === resourceId ? { ...r, completed: true } : r
    );
    await saveCoursePackOffline(userId, pack.course, pack.resources);
  }

  const item = {
    id: `${userId}::${courseId}::${resourceId}`,
    user_id: userId,
    course_id: courseId,
    resource_id: resourceId,
    queued_at: new Date().toISOString(),
  };
  try {
    const db = await openDB();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_QUEUE, 'readwrite');
      tx.objectStore(STORE_QUEUE).put(item);
      tx.oncomplete = resolve;
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  } catch {
    localStorage.setItem(`offline_q_${item.id}`, JSON.stringify(item));
  }
}

export async function flushOfflineCompletions(userId, apiFetch) {
  if (!userId || !navigator.onLine) return 0;
  let queued = [];
  try {
    const db = await openDB();
    queued = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_QUEUE, 'readonly');
      const req = tx.objectStore(STORE_QUEUE).getAll();
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => reject(req.error);
    });
    db.close();
  } catch {
    queued = Object.keys(localStorage)
      .filter((k) => k.startsWith(`offline_q_${userId}::`))
      .map((k) => {
        try {
          return JSON.parse(localStorage.getItem(k));
        } catch {
          return null;
        }
      })
      .filter(Boolean);
  }

  const mine = queued.filter((q) => q.user_id === userId);
  let synced = 0;
  for (const q of mine) {
    try {
      await apiFetch(`/api/courses/${q.course_id}/resources/${q.resource_id}/complete`, { method: 'POST' });
      synced += 1;
      try {
        const db = await openDB();
        await new Promise((resolve, reject) => {
          const tx = db.transaction(STORE_QUEUE, 'readwrite');
          tx.objectStore(STORE_QUEUE).delete(q.id);
          tx.oncomplete = resolve;
          tx.onerror = () => reject(tx.error);
        });
        db.close();
      } catch {
        localStorage.removeItem(`offline_q_${q.id}`);
      }
    } catch {
      // Leave queued if network or auth temporarily fails
    }
  }
  return synced;
}

export async function clearOfflineUserData(userId) {
  if (!userId) return;
  try {
    const db = await openDB();
    for (const storeName of [STORE_COURSES, STORE_QUEUE]) {
      const all = await new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, 'readonly');
        const req = tx.objectStore(storeName).getAll();
        req.onsuccess = () => resolve(req.result || []);
        req.onerror = () => reject(req.error);
      });
      const toDelete = all.filter((x) => x.user_id === userId);
      if (toDelete.length > 0) {
        await new Promise((resolve, reject) => {
          const tx = db.transaction(storeName, 'readwrite');
          const store = tx.objectStore(storeName);
          toDelete.forEach((x) => store.delete(x.key || x.id));
          tx.oncomplete = resolve;
          tx.onerror = () => reject(tx.error);
        });
      }
    }
    db.close();
  } catch {
    Object.keys(localStorage)
      .filter((k) => k.startsWith(`offline_pack_${userId}::`) || k.startsWith(`offline_q_${userId}::`))
      .forEach((k) => localStorage.removeItem(k));
  }
}
