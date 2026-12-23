
let currentQuestion = 0;
let answers = [];
let timeleft = quiz.duration_minutes*60;
let timerDisplay = document.getElementById("timer");
let submitted = false;

function updateTimer(){
    let minutes = Math.floor(timeleft/60);
    let seconds = timeleft % 60;
    timerDisplay.textContent = String (minutes).padStart(2,"0") + ":" + String (seconds).padStart(2,"0");
}
updateTimer();      //<--immediately start timer

let timerInterval = setInterval(function(){
    if (timeleft>0){
        timeleft--;
    updateTimer();      //34an kol 4wya t3ml refresh lel display
}
else {
    submitQuiz(true);
}
},
1000);             //<--function runs every 1s (1000ms)

let questionTitle = document.querySelector(".question-panel h2");
let questionInfo = document.querySelector(".question-info");
let answerOptions = document.querySelector(".answers");
let questionList = document.getElementById("question-list");
let answeredCount = document.getElementById("answered-count");
let remainingCount = document.getElementById("remaining-count")


function createNavigator() {
    for (let i = 0; i < questions.length; i++) {
        let button = document.createElement("button");

        button.type = "button";
        button.className = "question-number";
        button.textContent = i + 1;

        button.addEventListener("click", function() {
            currentQuestion = i;
            displayQuestion();
        });

        questionList.appendChild(button);
    }
}


function displayQuestion() {

    let question = questions[currentQuestion];

    questionTitle.textContent = question.question;

    questionInfo.innerHTML =
        "<span>Question " + (currentQuestion + 1) +
        " of " + questions.length + "</span>" +
        "<span>" + question.points + " points</span>";

    answerOptions.innerHTML = "";

    for (let i = 0; i < question.options.length; i++) {

        let label = document.createElement("label");
        label.className = "answer-option";

        let radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "answer";
        radio.value = i;
        radio.disabled = submitted;

        
        if (answers[currentQuestion] == i) {
            radio.checked = true;
        }

        
        radio.addEventListener("change", function() {
            answers[currentQuestion] = i;
            updateNavigator();
        });

        label.appendChild(radio);
        label.appendChild(
            document.createTextNode(" " + question.options[i])
        );

        answerOptions.appendChild(label);
    }

    updateNavigator();
}


function nextQuestion() {
    if (currentQuestion < questions.length - 1) {
        currentQuestion++;
        displayQuestion();
    }
}


function previousQuestion() {
    if (currentQuestion > 0) {
        currentQuestion--;
        displayQuestion();
    }
}


function updateNavigator() {
    let questionNumbers = questionList.children;

    for (let i = 0; i < questionNumbers.length; i++) {
        questionNumbers[i].classList.remove("active");
        questionNumbers[i].classList.remove("answered");

        if (i === currentQuestion) {
            questionNumbers[i].classList.add("active");
        }

        if (answers[i] !== undefined) {
            questionNumbers[i].classList.add("answered");
        }
    }

    let answered = answers.filter(answer => answer !== undefined).length;
    answeredCount.textContent = answered;
    remainingCount.textContent = questions.length - answered;
}

async function submitQuiz(auto = false){
    if (submitted) return;

    if (!auto) {
        let unanswered = [];

        for (let i = 0; i < questions.length; i++){
            if (answers[i] === undefined){
                unanswered.push(i + 1);
            }
        }

        if (unanswered.length > 0){
            let message = "You have " + unanswered.length +
                " unanswered question(s): " + unanswered.join(", ") +
                "\nDo you want to submit anyway?";

            if (!confirm(message)){
                return;
            }
        }
    }

    clearInterval(timerInterval);
    let submittedAnswers = [];

    for (let i = 0; i < questions.length; i++){
        if (answers[i] !== undefined) {
            submittedAnswers.push({
                question_id: questions[i].question_id,
                selected_answer: String.fromCharCode(65 + answers[i])
            });
        }
    }

    try {
        let response = await fetch("/submit-quiz/" + quiz.quiz_id,{
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({answers: submittedAnswers})
        });

        let result = await response.json();
        if (!response.ok) throw new Error(result.error);

        submitted = true;
        document.querySelectorAll(".answers input, .submit-button").forEach(function(element){
            element.disabled = true;
        });

        alert((auto ? "Time is up! Your quiz was auto-submitted.\n" : "Your quiz has been submitted!\n") +
            "Your score: " + result.total_score +
            "\nPercentage: " + result.percentage + "%");

    } catch (error){
        alert("Submission failed: " + error.message);
    }
}

document.querySelector(".next-button").addEventListener("click", nextQuestion);

document.querySelector(".previous-button").addEventListener("click", previousQuestion);

document.querySelector(".submit-button").addEventListener("click", function() {submitQuiz(false);});


createNavigator();
displayQuestion();