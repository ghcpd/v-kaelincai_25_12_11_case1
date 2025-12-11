// Greenfield Appointment Booking System JavaScript

document.addEventListener('DOMContentLoaded', function() {
    const dateInput = document.getElementById('appointment-date');
    const slotsContainer = document.getElementById('slots-container');
    const bookingForm = document.getElementById('booking-form');
    const bookForm = document.getElementById('book-form');
    const customerNameInput = document.getElementById('customer-name');
    const selectedSlotIdInput = document.getElementById('selected-slot-id');
    const bookingStatus = document.getElementById('booking-status');

    let selectedSlotId = null;

    // Initialize Flatpickr date picker
    const datePicker = flatpickr(dateInput, {
        dateFormat: "Y-m-d",
        minDate: "today",
        onChange: function(selectedDates, dateStr) {
            if (dateStr) {
                loadSlots(dateStr);
            }
        }
    });

    function loadSlots(date) {
        slotsContainer.innerHTML = '<p class="loading">Loading slots...</p>';

        fetch(`/api/slots?date=${date}`)
            .then(response => response.json())
            .then(data => {
                displaySlots(data.slots);
            })
            .catch(error => {
                console.error('Error loading slots:', error);
                slotsContainer.innerHTML = '<p class="loading">Error loading slots. Please try again.</p>';
            });
    }

    function displaySlots(slots) {
        if (slots.length === 0) {
            slotsContainer.innerHTML = '<p class="loading">No available slots for this date.</p>';
            return;
        }

        slotsContainer.innerHTML = '';
        slots.forEach(slot => {
            const slotCard = document.createElement('div');
            slotCard.className = 'slot-card';
            slotCard.innerHTML = `
                <div class="slot-time">${slot.time}</div>
                <div class="slot-date">${slot.date}</div>
            `;
            slotCard.addEventListener('click', () => selectSlot(slot.id, slotCard));
            slotsContainer.appendChild(slotCard);
        });
    }

    function selectSlot(slotId, cardElement) {
        // Remove previous selection
        document.querySelectorAll('.slot-card.selected').forEach(card => {
            card.classList.remove('selected');
        });

        // Select new slot
        cardElement.classList.add('selected');
        selectedSlotId = slotId;
        selectedSlotIdInput.value = slotId;

        // Show booking form
        bookingForm.style.display = 'block';
        bookingStatus.innerHTML = '';
    }

    bookForm.addEventListener('submit', function(e) {
        e.preventDefault();

        const customerName = customerNameInput.value.trim();
        if (!customerName || !selectedSlotId) {
            showStatus('Please select a slot and enter your name.', 'error');
            return;
        }

        // Generate idempotency key
        const idempotencyKey = generateIdempotencyKey();

        showStatus('Booking appointment...', '');

        fetch('/api/book', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Idempotency-Key': idempotencyKey
            },
            body: JSON.stringify({
                slot_id: selectedSlotId,
                customer_name: customerName
            })
        })
        .then(response => response.json())
        .then(data => {
            if (data.error) {
                showStatus(data.error, 'error');
            } else {
                showStatus(`Appointment booked successfully! ID: ${data.appointment_id}`, 'success');
                // Reset form
                customerNameInput.value = '';
                bookingForm.style.display = 'none';
                selectedSlotId = null;
                // Reload slots
                const selectedDate = datePicker.selectedDates[0];
                if (selectedDate) {
                    loadSlots(datePicker.formatDate(selectedDate, "Y-m-d"));
                }
            }
        })
        .catch(error => {
            console.error('Error booking appointment:', error);
            showStatus('Error booking appointment. Please try again.', 'error');
        });
    });

    function showStatus(message, type) {
        bookingStatus.textContent = message;
        bookingStatus.className = `status-message ${type}`;
    }

    function generateIdempotencyKey() {
        return 'req_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
    }
});