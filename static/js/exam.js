"use strict";

// =====================================
// CONFIGURATION
// =====================================

const questions = [
    {
        text: "What is the capital of Egypt?",
        image: "",
        options: [
            "Alexandria",
            "Cairo",
            "Giza",
            "Luxor"
        ]
    },
    {
        text: "Which language is used to structure web pages?",
        image: "",
        options: [
            "Python",
            "CSS",
            "HTML",
            "Java"
        ]
    },
    {
        text: "What does CPU stand for?",
        image: "",
        options: [
            "Central Processing Unit",
            "Computer Personal Unit",
            "Central Program Utility",
            "Control Processing User"
        ]
    }
];

const token = document.querySelector(
    'meta[name="exam-token"]'
).content;

let answers = {};
let currentQuestion = 0;
let timeLeft = 0;

let submitted = false;
let submitting = false;

let countdown = null;
let saveQueue = Promise.resolve();

const timer = document.getElementById("timer");
const saveStatus = document.getElementById("saveStatus");


// =====================================
// DISPLAY QUESTION
// =====================================

function showQuestion(index) {

    if (submitted || submitting) return;

    if (index < 0 || index >= questions.length) return;

    currentQuestion = index;

    const question = questions[index];

    document.getElementById("questionNumber").textContent =
        "QUESTION " + String(index + 1).padStart(2, "0");

    document.getElementById("questionText").textContent =
        question.text;

    const imageContainer = document.getElementById(
        "questionImageContainer"
    );

    if (question.image) {

        imageContainer.hidden = false;

        document.getElementById("questionImage").src =
            question.image;

    } else {

        imageContainer.hidden = true;

    }

    const optionsContainer = document.getElementById(
        "optionsContainer"
    );

    optionsContainer.innerHTML = "";

    question.options.forEach((option, i) => {

        const letter = ["A", "B", "C", "D"][i];

        const label = document.createElement("label");
        label.className = "option";

        const input = document.createElement("input");

        input.type = "radio";
        input.name = "answer";
        input.value = letter;
        input.checked = answers[index] === letter;

        input.addEventListener("change", async () => {

            answers[index] = letter;

            updateNavigation();

            await queueSave();

        });

        const letterSpan = document.createElement("span");
        letterSpan.className = "option-letter";
        letterSpan.textContent = letter;

        const textSpan = document.createElement("span");
        textSpan.textContent = option;

        label.append(input, letterSpan, textSpan);

        optionsContainer.appendChild(label);

    });

    document.getElementById("previousBtn").disabled =
        index === 0;

    document.getElementById("nextBtn").disabled =
        index === questions.length - 1;

    document.getElementById("progressText").textContent =
        `Question ${index + 1} of ${questions.length}`;

    document.getElementById("progressFill").style.width =
        ((index + 1) / questions.length * 100) + "%";

    updateNavigation();

}


// =====================================
// NAVIGATION
// =====================================

function updateNavigation() {

    document.querySelectorAll(".number").forEach(
        (button, index) => {

            button.classList.toggle(
                "active",
                index === currentQuestion
            );

            button.classList.toggle(
                "answered",
                answers[index] !== undefined
            );

        }
    );

}


document.getElementById("previousBtn").onclick = async () => {

    if (currentQuestion > 0) {

        showQuestion(currentQuestion - 1);

        await queueSave();

    }

};


document.getElementById("nextBtn").onclick = async () => {

    if (currentQuestion < questions.length - 1) {

        showQuestion(currentQuestion + 1);

        await queueSave();

    }

};


document.querySelectorAll(".number").forEach(
    (button, index) => {

        button.onclick = async () => {

            showQuestion(index);

            await queueSave();

        };

    }
);


// =====================================
// SAVE PROGRESS
// =====================================

function queueSave() {

    const snapshot = {
        answers: { ...answers },
        current_question: currentQuestion,
        exam_token: token
    };

    saveQueue = saveQueue.then(async () => {

        if (submitted || submitting) return;

        saveStatus.textContent = "Saving your answers...";

        try {

            const response = await fetch("/save-progress", {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify(snapshot)

            });

            const data = await response.json();

            if (response.status === 409 && data.submitted) {

                await loadExamState();

                return;

            }

            if (!response.ok) {

                throw new Error(data.error || "Save failed");

            }

            saveStatus.textContent = "✓ Answers saved automatically";

        } catch (error) {

            console.error(error);

            saveStatus.textContent =
                "Could not save answers. Check your connection.";

        }

    });

    return saveQueue;

}


// =====================================
// TIMER
// =====================================

function displayTime() {

    const minutes = Math.floor(timeLeft / 60);
    const seconds = timeLeft % 60;

    timer.textContent =
        String(minutes).padStart(2, "0") + ":" +
        String(seconds).padStart(2, "0");

    timer.classList.toggle("warning", timeLeft <= 60);

}


function startTimer() {

    if (countdown) clearInterval(countdown);

    displayTime();

    countdown = setInterval(() => {

        if (submitted) return;

        timeLeft--;

        if (timeLeft <= 0) {

            timeLeft = 0;

            displayTime();

            clearInterval(countdown);

            submitExam(true);

            return;

        }

        displayTime();

    }, 1000);

}


// =====================================
// LOAD SAVED EXAM
// =====================================

async function loadExamState() {

    try {

        const response = await fetch("/exam-state", {
            cache: "no-store"
        });

        const data = await response.json();

        if (!response.ok) {

            throw new Error(data.error || "Could not load exam");

        }

        if (data.submitted) {

            submitted = true;

            showFinishedScreen(
                data.answers || {},
                "Your exam has already been submitted."
            );

            return;

        }

        answers = data.answers || {};

        currentQuestion = data.current_question || 0;

        timeLeft = data.remaining_seconds;

        showQuestion(currentQuestion);

        startTimer();

        saveStatus.textContent =
            "✓ Your exam is ready. Your progress is saved automatically.";

    } catch (error) {

        console.error(error);

        saveStatus.textContent =
            "Could not load your exam. Please refresh the page.";

        alert(
            "Could not load your exam. Please check your connection."
        );

    }

}


// =====================================
// FINISHED SCREEN
// =====================================

function showFinishedScreen(savedAnswers, message) {

    submitted = true;

    if (countdown) clearInterval(countdown);

    const studentName =
        document.getElementById("studentName").textContent;

    const studentID =
        document.getElementById("studentID").textContent;

    const answeredCount =
        Object.keys(savedAnswers).length;

    document.querySelector(".exam-container").innerHTML = `

        <section class="finished-card">

            <div class="finished-icon">✓</div>

            <h1>Exam Submitted!</h1>

            <p>${message}</p>

            <h3>${studentName}</h3>

            <p>Student ID: ${studentID}</p>

            <p>
                Answered: ${answeredCount} / ${questions.length}
            </p>

        </section>

    `;

}


// =====================================
// SUBMIT EXAM
// =====================================

async function submitExam(autoSubmit = false) {

    if (submitted || submitting) return;

    if (!autoSubmit) {

        const confirmed = confirm(
            "Are you sure you want to submit your exam?"
        );

        if (!confirmed) return;

    }

    submitting = true;

    const submitButton = document.getElementById("submitBtn");

    submitButton.disabled = true;

    saveStatus.textContent = "Submitting your exam...";

    try {

        // انتظر انتهاء عمليات الحفظ السابقة
        await saveQueue;

        const response = await fetch("/submit-exam", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({

                answers: answers,

                auto_submit: autoSubmit,

                exam_token: token

            })

        });

        const data = await response.json();

        if (!response.ok) {

            throw new Error(data.error || "Submission failed");

        }

        submitted = true;

        showFinishedScreen(
            answers,
            autoSubmit
                ? "Your time is over. Your exam has been submitted."
                : "Your answers have been submitted successfully."
        );

    } catch (error) {

        console.error(error);

        submitting = false;

        submitButton.disabled = false;

        alert(
            "Could not submit your exam. Please check your connection and try again."
        );

    }

}


// =====================================
// SUBMIT BUTTON
// =====================================

document.getElementById("submitBtn").onclick = () => {

    submitExam(false);

};


// =====================================
// START
// =====================================

loadExamState();